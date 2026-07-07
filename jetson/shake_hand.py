#!/usr/bin/env python3
"""
shake_hand.py - Poignée de main réactive via capteur tactile de paume
Le robot détecte quand on pose la main dans sa paume et serre en retour.

Lancement :
    python3.8 shake_hand.py
"""

from pymodbus.client import ModbusTcpClient
import time
import struct

# =============================================
#   CONFIG
# =============================================

IP        = '192.168.123.211'   # main gauche (192.168.123.210 pour la droite)
PORT      = 6000
DEVICE_ID = 1

# Registres
REG_POS_SET   = 1474   # position setpoint (0=ouvert -> 1000=fermé), x6 doigts
REG_SPEED_SET = 1522   # vitesse setpoint (0-1000), x6 doigts
REG_FORCE_ACT = 1582   # force actuelle (grammes, signé), x6 doigts
REG_PALM      = 4900   # paume tactile, 112 points (grille 8x14, 0-4095)
PALM_COUNT    = 112

# Seuils paume
PALM_CONTACT_POINTS  = 3     # nb points actifs pour détecter un contact
PALM_RELEASE_POINTS  = 1     # nb points sous lequel on considère la paume libre
PALM_CONTACT_TOTAL   = 100   # somme totale minimale pour valider le contact

# Serrage
TARGET_GRIP  = 400   # position cible de fermeture (0-1000)
MAX_GRIP     = 2000  # sécurité : force max (grammes) avant réduction du grip
GRIP_STEP    = 30    # incrément de fermeture par cycle (progressivité)
SPEED        = 250   # vitesse de fermeture (0-1000)

# =============================================
#   ÉTATS
# =============================================

STATE_WAITING   = 0
STATE_CLOSING   = 1
STATE_HOLDING   = 2
STATE_RELEASING = 3

STATE_NAMES = {
    STATE_WAITING:   'EN ATTENTE',
    STATE_CLOSING:   'FERMETURE',
    STATE_HOLDING:   'SERRAGE',
    STATE_RELEASING: 'RELACHEMENT',
}

# =============================================
#   FONCTIONS MODBUS
# =============================================

def read_palm(client):
    """Lit les 112 points du capteur tactile de paume."""
    r = client.read_holding_registers(REG_PALM, PALM_COUNT, DEVICE_ID)
    if not r.isError():
        return r.registers
    return None


def read_force(client):
    """Lit la force actuelle des 6 doigts (valeurs signées, en grammes)."""
    response = client.read_holding_registers(REG_FORCE_ACT, 6, DEVICE_ID)
    if not response.isError():
        packed = struct.pack('>' + 'H' * 6, *response.registers)
        return list(struct.unpack('>' + 'h' * 6, packed))
    return None


def set_position(client, positions):
    client.write_registers(REG_POS_SET, positions, DEVICE_ID)


def set_speed(client, speed):
    client.write_registers(REG_SPEED_SET, [speed] * 6, DEVICE_ID)


def open_hand(client):
    set_position(client, [0, 0, 0, 0, 0, 0])


def close_hand(client, value):
    v = max(0, min(value, 1000))
    set_position(client, [v, v, v, v, v, v])


def palm_contact(palm_data):
    """Détecte un contact franc sur la paume (nb de points actifs + somme totale)."""
    if palm_data is None:
        return False, 0, 0
    total     = sum(palm_data)
    nb_points = sum(1 for v in palm_data if v > 0)
    contact   = nb_points >= PALM_CONTACT_POINTS and total >= PALM_CONTACT_TOTAL
    return contact, nb_points, total

# =============================================
#   MAIN
# =============================================

def main():
    print("=== Shake Hand (capteur paume) ===")
    print(f"Connexion à {IP}:{PORT}...")

    client = ModbusTcpClient(IP, port=PORT)
    if not client.connect():
        print("Erreur connexion !")
        return

    print("Connecté !")
    set_speed(client, SPEED)
    time.sleep(0.2)
    open_hand(client)
    time.sleep(1)

    state      = STATE_WAITING
    grip_value = 0

    print(f"\nÉtat : {STATE_NAMES[state]}")
    print("Tendez la main vers la paume du robot...")

    try:
        while True:
            palm   = read_palm(client)
            forces = read_force(client)

            contact, nb_pts, total = palm_contact(palm)
            avg_force = sum(forces[:5]) / 5 if forces else 0

            # --- Machine d'état ---

            if state == STATE_WAITING:
                if contact:
                    state      = STATE_CLOSING
                    grip_value = 0
                    print(f"\nÉtat : {STATE_NAMES[state]} "
                          f"(paume: {nb_pts} pts, total={total})")

            elif state == STATE_CLOSING:
                # Fermer progressivement
                grip_value = min(grip_value + GRIP_STEP, TARGET_GRIP)
                close_hand(client, grip_value)

                if grip_value >= TARGET_GRIP:
                    state = STATE_HOLDING
                    print(f"\nÉtat : {STATE_NAMES[state]} (grip={grip_value})")

                # Si on relâche pendant la fermeture
                if not contact and nb_pts < PALM_RELEASE_POINTS:
                    state = STATE_RELEASING
                    print(f"\nÉtat : {STATE_NAMES[state]} (relâchement détecté)")

            elif state == STATE_HOLDING:
                # Sécurité force max
                if forces and max(forces[:5]) > MAX_GRIP:
                    grip_value = max(grip_value - 50, 100)
                    close_hand(client, grip_value)
                    print(f"  ⚠️  Force max → réduction ({grip_value})")

                # Détecter relâchement paume
                if not contact and nb_pts < PALM_RELEASE_POINTS:
                    state = STATE_RELEASING
                    print(f"\nÉtat : {STATE_NAMES[state]}")

            elif state == STATE_RELEASING:
                open_hand(client)
                time.sleep(0.8)
                state      = STATE_WAITING
                grip_value = 0
                print(f"\nÉtat : {STATE_NAMES[state]}")
                print("Tendez la main vers la paume du robot...")

            # Affichage
            if state != STATE_WAITING:
                print(f"  paume={nb_pts:3d}pts  force_avg={avg_force:5.0f}  grip={grip_value:4d}",
                      end='\r')

            time.sleep(0.05)

    except KeyboardInterrupt:
        print("\n\nArrêt...")
        open_hand(client)
        time.sleep(0.5)
        client.close()
        print("Done !")


if __name__ == '__main__':
    main()

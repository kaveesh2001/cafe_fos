"""Create a staff account:  python create_user.py"""

from getpass import getpass

from services.auth_service import create_user
from utils.exceptions import CafeError


def main():
    username = input("Username: ")
    role = input("Role (admin / cashier): ")
    password = getpass("Password (hidden): ")
    if password != getpass("Password again: "):
        print("The two passwords are different. Nothing was saved.")
        return
    try:
        user = create_user(username, password, role)
    except CafeError as error:
        print("Not saved:", error)
        return
    print(f"Created {user['role']} account '{user['username']}'.")


if __name__ == "__main__":
    main()
from getpass import getpass

from app.application.services import AccountService
from app.infrastructure.database import Database
from app.settings import database_path


def main():
    database = Database(database_path())
    database.initialize()
    email = input("Электронная почта администратора: ")
    password = getpass("Пароль (от 8 символов): ")
    try:
        AccountService(database).register(email, password, is_admin=True)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print("Учётная запись администратора создана.")


if __name__ == "__main__":
    main()

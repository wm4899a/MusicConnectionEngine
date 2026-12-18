import os
import psycopg

def get_connection():
    database_url = os.getenv("DATABASE_URL")

    if database_url:
        return psycopg.connect(database_url)

    return psycopg.connect(
        dbname=os.getenv("DB_NAME", "music_connection_engine"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432"))
    )


if __name__ == "__main__":
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT current_database(), current_user;"
                )
                result = cur.fetchone()

                print("Database:", result[0])
                print("User:", result[1])
                print("Connection successful!")

    except psycopg.Error as error:
        print("Database connection failed:", error)

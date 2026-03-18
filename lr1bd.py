import mysql.connector
from sqlalchemy import create_engine
import pandas as pd

class Database:
    def __init__(self, table_name: str, db_config: dict):
        self.db_config = db_config
        self.table_name = table_name
        self.connection = mysql.connector.connect(**db_config)
        # Курсор со словарями – удобно для DataFrame
        self.cursor = self.connection.cursor(dictionary=True)
        # Создаём движок SQLAlchemy для методов, использующих pandas.to_sql
        self.engine = create_engine(
            f"mysql+mysqlconnector://{db_config['user']}:{db_config['password']}"
            f"@{db_config['host']}/{db_config['database']}"
        )

    def close(self):
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


    def _execute_query(self, query: str, params: tuple = ()):
        self.cursor.execute(query, params)
        # Если есть описание, то запрос возвращает данные (SELECT, SHOW, DESCRIBE, EXPLAIN и т.п.)
        if self.cursor.description is not None:
            return self.cursor.fetchall()
        else:
            self.connection.commit()
            return None

    def create(self, table_name: str, columns: dict):

        col_defs = ", ".join([f"`{name}` {typ}" for name, typ in columns.items()])
        query = f"""
            CREATE TABLE IF NOT EXISTS `{table_name}` (
                id INT AUTO_INCREMENT PRIMARY KEY,
                {col_defs}
            )
        """
        self._execute_query(query)
        print(f"Таблица '{table_name}' создана.")

    def insert(self, table_name: str, data: dict):
        columns = ", ".join([f"`{k}`" for k in data.keys()])
        placeholders = ", ".join(["%s"] * len(data))
        query = f"INSERT INTO `{table_name}` ({columns}) VALUES ({placeholders})"
        self._execute_query(query, tuple(data.values()))
        print("Строка вставлена.")

    def select_all(self, table_name: str) -> pd.DataFrame:
        result = self._execute_query(f"SELECT * FROM `{table_name}`")
        return pd.DataFrame(result)

    def update(self, table_name: str, row_id: int, column: str, new_value):
        query = f"UPDATE `{table_name}` SET `{column}` = %s WHERE id = %s"
        self._execute_query(query, (new_value, row_id))
        print("Строка обновлена.")

    def delete_row_by_id(self, table_name: str, row_id: int):
        query = f"DELETE FROM `{table_name}` WHERE id = %s"
        self._execute_query(query, (row_id,))
        print(f"Строка с id {row_id} удалена.")

    # 1. Вывод конкретного столбца с сортировкой
    def select_column_ordered(self, table_name: str, column: str, ascending: bool = True) -> pd.DataFrame:
        order = "ASC" if ascending else "DESC"
        # Важно: имена столбцов не параметризуются, но мы берём их из кода, а не от пользователя
        query = f"SELECT `{column}` FROM `{table_name}` ORDER BY `{column}` {order}"
        result = self._execute_query(query)
        return pd.DataFrame(result)

    # 2. Вывод диапазона строк по id
    def select_by_id_range(self, table_name: str, start_id: int, end_id: int) -> pd.DataFrame:
        """Возвращает строки с id от start_id до end_id включительно."""
        query = f"SELECT * FROM `{table_name}` WHERE id BETWEEN %s AND %s"
        result = self._execute_query(query, (start_id, end_id))
        return pd.DataFrame(result)

    # 3. Удаление диапазона строк по id (одним запросом)
    def delete_by_id_range(self, table_name: str, start_id: int, end_id: int):
        """Удаляет строки с id в заданном диапазоне."""
        query = f"DELETE FROM `{table_name}` WHERE id BETWEEN %s AND %s"
        self._execute_query(query, (start_id, end_id))
        print(f"Удалены строки с id от {start_id} до {end_id}.")

    # 4. Вывод структуры таблицы
    def describe(self, table_name: str) -> pd.DataFrame:
        result = self._execute_query(f"DESCRIBE `{table_name}`")
        return pd.DataFrame(result)

    # 5. Вывод строк, содержащих конкретное значение в конкретном столбце
    def select_by_column_value(self, table_name: str, column: str, value) -> pd.DataFrame:
        query = f"SELECT * FROM `{table_name}` WHERE `{column}` = %s"
        result = self._execute_query(query, (value,))
        return pd.DataFrame(result)

    # 6. Удаление таблицы
    def drop_table(self, table_name: str):
        query = f"DROP TABLE IF EXISTS `{table_name}`"
        self._execute_query(query)
        print(f"Таблица '{table_name}' удалена.")

    # 7. Добавление и удаление столбца
    def add_column(self, table_name: str, column: str, data_type: str):
        query = f"ALTER TABLE `{table_name}` ADD COLUMN `{column}` {data_type}"
        self._execute_query(query)
        print(f"Столбец '{column}' добавлен.")

    def delete_column(self, table_name: str, column: str):
        query = f"ALTER TABLE `{table_name}` DROP COLUMN `{column}`"
        self._execute_query(query)
        print(f"Столбец '{column}' удалён.")

    # 8. Экспорт и импорт таблицы в CSV
    def export_to_csv(self, table_name: str, file_path: str = None):
        df = self.select_all(table_name)
        if file_path is None:
            file_path = f"{table_name}_export.csv"
        df.to_csv(file_path, index=False)
        print(f"Таблица экспортирована в {file_path}")

    def import_from_csv(self, table_name: str, file_path: str):
        df = pd.read_csv(file_path)
        df.to_sql(name=table_name, con=self.engine, if_exists='append', index=False)
        print(f"Данные из {file_path} импортированы в таблицу '{table_name}'.")

    @staticmethod
    def escape_sql_string(value: str) -> str:
        trans_table = {ord(ch): None for ch in ',:.&!?"\n\t@\'’Ö'}
        return value.translate(trans_table)

    def foreign_key(self, table_from: str, column: str, table_to: str):
        query = f"""
            ALTER TABLE `{table_from}`
            ADD FOREIGN KEY (`{column}`) REFERENCES `{table_to}`(`id`)
            ON DELETE RESTRICT ON UPDATE RESTRICT
        """
        self._execute_query(query)
        print(f"Внешний ключ добавлен: {table_from}.{column} -> {table_to}.id")

if __name__ == "__main__":
    db_config = {
        'user': 'j30084097_5100',
        'password': 'Lazmishka510',
        'host': 'mysql.65e3ab49565f.hosting.myjino.ru',
        'database': 'j30084097_lazmishka'
    }

    with Database("students", db_config) as db:
        db = Database("students", db_config)

        columns = {
            'name': 'VARCHAR(100)',
            'age': 'INT',
            'grade': 'FLOAT'
        }

        db.drop_table("students")
        db.create("students", columns)

        # Создаём таблицу
        db.create("students", columns)

        # Вставка данных
        db.insert("students", {'name': 'Михаил Лазарев', 'age': 18, 'grade': 4.58})
        db.insert("students", {'name': 'Семен Бакин', 'age': 19, 'grade': 5.0})
        db.insert("students", {'name': 'Евгений Евгеньев', 'age': 26, 'grade': 3.67})
        db.insert("students", {'name': 'Саске Учиха', 'age': 18, 'grade': 4.22})
        db.insert("students", {'name': 'Рок Ли', 'age': 17, 'grade': 2.6})

        # Выборка столбца с сортировкой по убыванию, по возрастанию делается почти так же
        # Получаем столбец 'age', отсортированный по убыванию
        df_ages = db.select_column_ordered("students", "age", ascending=False)
        print("Столбец age (убывание):")
        print(df_ages)


        # Вывод диапазона строк по id
        df_range = db.select_by_id_range("students", 2, 4)
        print("Строки с id от 2 до 4:")
        print(df_range)

        # Удаление диапазона строк по id
        db.delete_by_id_range("students", 3, 3)
        print("После удаления id=3:")
        print(db.select_all("students"))

        # Вывод структуры
        structure = db.describe("students")
        print("Структура таблицы students:")
        print(structure)

        # Вывод строк, содержащих конкретное значение в конкретном столбце
        df_matches = db.select_by_column_value("students", "name", "Саске Учиха")
        print("Строки с именем 'Саске Учиха':")
        print(df_matches)

        # Удаление таблицы
        #db.drop_table("students")


        # Добавление и удаление нового столбца
        # Добавление столбца
        db.add_column("students", "email", "VARCHAR(255)")
        print("Структура после добавления email:")
        print(db.describe("students"))
        # Удаление столбца
        db.delete_column("students", "email")
        print("Структура после удаления email:")
        print(db.describe("students"))

        # Экспорт в CSV

        db.export_to_csv("students", "students.csv")
        # Очистим таблицу (удалим все строки)
        db.delete_by_id_range("students", 1, 1000)  # предполагаем, что id до 1000

        # Импорт из CSV
        db.import_from_csv("students", "students.csv")
        # Проверим, что данные восстановились
        print("После импорта:")
        print(db.select_all("students"))
        pass
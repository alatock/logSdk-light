"""Библиотека: число -> имя файла из JSON-конфига.

Использование как библиотеки:

    from get_name import name_by_number

    n = 2                          # число в переменной
    file_name = name_by_number(n)  # -> "image.png"

Можно и из командной строки (старое поведение):

    py get_name.py 2
"""
import json
import sys
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).with_name("config.json")

__all__ = ["load_config", "name_by_number"]


def load_config(path=DEFAULT_CONFIG):
    """Читает JSON-конфиг и возвращает его как список/словарь."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def name_by_number(number, config=None, config_path=DEFAULT_CONFIG) -> str:
    """Возвращает имя из конфига по числу.

    Аргументы:
        number      -- число (int, либо строка вида "2" -- приводится к int)
        config      -- уже загруженные данные конфига;
                       если None, конфиг читается из config_path
        config_path -- путь к JSON-конфигу (по умолчанию config.json
                       рядом с этим модулем)

    Исключения:
        ValueError -- number не является числом
        KeyError   -- в конфиге нет элемента с таким номером
        TypeError  -- конфиг не список и не словарь
    """
    try:
        number = int(number)
    except (TypeError, ValueError):
        raise ValueError(f"Ожидалось число, получено: {number!r}") from None

    data = config if config is not None else load_config(config_path)

    if isinstance(data, list):
        try:
            return data[number]
        except IndexError:
            raise KeyError(f"В конфиге нет элемента с номером {number}") from None

    if isinstance(data, dict):
        if number in data:
            return data[number]
        if str(number) in data:
            return data[str(number)]
        raise KeyError(f"В конфиге нет элемента с номером {number}")

    raise TypeError("Неподдерживаемая структура конфига")


def _main(argv):
    if len(argv) != 2:
        sys.exit("Использование: python get_name.py <число>")
    try:
        print(name_by_number(argv[1]))
    except (ValueError, KeyError, TypeError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    _main(sys.argv)

# 2-я ступень компилятора loGsdk v 0.5: мнемоники (dopfile.txt) -> машинный код (execute.asm.txt)
# Перепись assembly_compiller.py из v 0.4. Отличия от старой версии:
#   - понимает ОБА формата мнемоник:
#       старый:  add (0)(12)(11)(9){метка}   / non (0)(0)(0)(0)[метка]
#       новый:   add(12,11,9)                / [метка]  (флаг --v2 у 1-й ступени)
#   - метки регистронезависимы и без лимита (раньше: только LB1..LB60 верхним регистром,
#     из-за чего все переходы старых программ улетали в адрес 0)
#   - имя метки больше не склеивается с опкодом (раньше non[..][main] давало "nonmain")
#   - [...] у wam считается массивом данных, а не меткой
#   - корректный останов по [STP] / hlt / концу файла (раньше: падение на [STP])
#   - кодируются mul/div/mli/dvi/mov и новые команды (shl/shr/xin/mod/and/or/xor/cal/ret)
#   - gmp и wam пока не кодируются: вместо них нулевое слово-плейсхолдер + предупреждение
#     (слово занимает свой адрес, поэтому адреса остальных меток не съезжают)
#
# Формат машинного слова (16 hex-символов):
#   [P:1][слот1:2][OP:1][слот2:4][слот3:4][слот4:4]
#   P  - префикс (подкоманда внутри семейства), OP - основной опкод.
#   Кодировки существующих команд полностью совпадают со старой версией (см. ISA.md).
# Адрес перехода = номер строки-слова в файле (как и раньше).

import re
import sys
from pathlib import Path

runfile = Path(__file__).parent

# вход/выход можно переопределить аргументами командной строки:
#   python assembly_compiller.py [dopfile.txt] [execute.asm.txt]
inputfile = runfile / 'dopfile.txt'
outputfile = runfile / 'execute.asm.txt'
if len(sys.argv) > 1:
    inputfile = Path(sys.argv[1])
if len(sys.argv) > 2:
    outputfile = Path(sys.argv[2])

# ---------------------------------------------------------------- таблица кодировок
# мнемоника -> (префикс P, опкод OP)
OPCODES = {
    # --- существующие кодировки (из v 0.4, не менялись) ---
    "add": ("0", "1"),
    "sub": ("0", "2"),
    "sbi": ("1", "2"),   # вычитание константы
    "ldi": ("1", "3"),   # загрузка константы
    "adi": ("0", "4"),   # прибавление константы
    "jmp": ("0", "5"),
    "brh": ("0", "6"),   # переход если равно
    "brn": ("1", "6"),   # переход если рег == числу
    "brp": ("2", "6"),   # переход если больше
    "brm": ("3", "6"),   # переход если меньше
    "lrm": ("0", "7"),   # память -> регистр (адрес константой)
    "rlm": ("5", "7"),   # память -> регистр (адрес в регистре)
    "wrm": ("0", "8"),   # регистр -> память (адрес константой)
    "rwm": ("5", "8"),   # регистр -> память (адрес в регистре)
    "wnm": ("6", "8"),   # число -> память
    "orp": ("0", "9"),   # вывод регистра в порт
    "omp": ("0", "a"),   # вывод ячейки памяти в порт
    "onp": ("0", "b"),   # вывод числа в порт
    "irp": ("0", "c"),   # ввод из порта в регистр
    "inp": ("1", "c"),
    # --- новые кодировки (v 0.5, см. ISA.md) ---
    "mov": ("0", "3"),   # пересылка регистра (семейство ldi)
    "shl": ("1", "4"),   # сдвиг влево на константу
    "shr": ("2", "4"),   # сдвиг вправо на константу
    "xin": ("3", "4"),   # xor с константой (NOT = xin с '-1')
    "mli": ("4", "4"),   # умножение на константу
    "dvi": ("5", "4"),   # деление на константу
    "cal": ("1", "5"),   # вызов подпрограммы (адрес как у jmp)
    "ret": ("2", "5"),   # возврат из подпрограммы
    "mul": ("0", "f"),   # семейство f: расширенная арифметика (регистр-форма)
    "div": ("1", "f"),
    "mod": ("2", "f"),
    "and": ("3", "f"),
    "or":  ("4", "f"),
    "xor": ("5", "f"),
}

# команды с фиксированным словом (без операндов)
CONST_WORDS = {
    "non": "0000000000000000",
    "sht": "0000000000000000",           # сдвиговое слово-заголовок, {SHIFT} игнорируется
    "hlt": "000d000000000001",
    "crg": "000e000000000001",
}

# команды, у которых в поле слота2 лежит адрес метки
JUMP_OPS = {"jmp", "cal", "brh", "brn", "brp", "brm"}

# пока не кодируем: плейсхолдер-слово (адрес занимает, чтобы метки не съезжали)
SKIPPED_OPS = {"gmp", "wam"}
PLACEHOLDER = "0000000000000000"

warnings = []

# ---------------------------------------------------------------- разбор строки
def parse_line(line):
    """строка мнемоники -> (опкод, [слот1..слот4], метка_перехода_или_None)"""
    m = re.match(r"\s*([a-z_]+)", line)
    opcode = m.group(1) if m else ""

    # операнды: старый формат - по числу в каждой скобке, новый - всё в одной скобке через запятую
    parens = re.findall(r"\(([^)]*)\)", line)
    vals = []
    for p in parens:
        vals.extend(v.strip() for v in p.split(","))
    vals = [v for v in vals if v != ""]
    if not vals:
        slots = ["0", "0", "0", "0"]
    elif len(vals) >= 4:
        slots = vals[:4]
    else:
        # новый формат: первый (всегда нулевой) слот опущен - добавляем его сами
        slots = (["0"] + vals + ["0", "0", "0"])[:4]

    lm = re.search(r"\{([A-Za-z0-9._]+)\}", line)
    label = lm.group(1) if lm else None
    return opcode, slots, label

def to_hex(value, hexdigits, lineno):
    """число (может быть отрицательным) -> hex-поле фиксированной ширины, допкод 16/8 бит"""
    try:
        v = int(value)
    except ValueError:
        raise SyntaxError(f"строка {lineno}: не число в операнде: '{value}'")
    limit = 1 << (4 * hexdigits)
    if v < 0:
        v += limit          # дополнительный код: -1 -> ffff
    if not 0 <= v < limit:
        warnings.append(f"строка {lineno}: операнд {value} не влезает в {hexdigits} hex-разрядов, обрезан")
        v &= limit - 1
    return format(v, "x").zfill(hexdigits)

# ---------------------------------------------------------------- проход 1: метки
def collect_labels(lines):
    """метки из [...] -> их номера строк. [STP] - конец программы, wam[...] - массив, не метка."""
    labels = {}
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if line.startswith("[STP]"):
            break
        m = re.match(r"\s*([a-z_]+)", line)
        opcode = m.group(1) if m else ""
        if opcode == "wam":
            continue    # у wam в скобках массив данных
        lm = re.search(r"\[([A-Za-z0-9_]+)\]", line)
        if lm:
            name = lm.group(1).lower()
            if name in labels:
                warnings.append(f"строка {idx + 1}: метка '{lm.group(1)}' объявлена повторно (берётся последняя)")
            labels[name] = idx
    return labels

# ---------------------------------------------------------------- проход 2: кодирование
def encode_line(line, labels, lineno):
    opcode, slots, label = parse_line(line)

    if opcode == "":
        if re.search(r"\[([A-Za-z0-9_]+)\]", line):
            return PLACEHOLDER    # строка-определение метки нового формата: [имя]
        warnings.append(f"строка {lineno}: строка без опкода -> нулевое слово")
        return PLACEHOLDER
    if opcode in CONST_WORDS:
        return CONST_WORDS[opcode]
    if opcode in SKIPPED_OPS:
        warnings.append(f"строка {lineno}: '{opcode}' пока не кодируется в машинный код -> нулевое слово-плейсхолдер")
        return PLACEHOLDER
    if opcode not in OPCODES:
        raise SyntaxError(f"строка {lineno}: неизвестный опкод '{opcode}'")

    p, op = OPCODES[opcode]
    slot1 = to_hex(slots[0], 2, lineno)

    if opcode in JUMP_OPS:
        if label is None:
            raise SyntaxError(f"строка {lineno}: у '{opcode}' нет метки перехода {{...}}")
        key = label.lower()
        if key not in labels:
            raise SyntaxError(f"строка {lineno}: переход на несуществующую метку '{label}'")
        slot2 = to_hex(labels[key], 4, lineno)   # адрес = номер слова-строки
    else:
        slot2 = to_hex(slots[1], 4, lineno)

    slot3 = to_hex(slots[2], 4, lineno)
    slot4 = to_hex(slots[3], 4, lineno)
    return p + slot1 + op + slot2 + slot3 + slot4

def compile_lines(lines):
    """список строк мнемоник -> список машинных слов"""
    labels = collect_labels(lines)
    words = []
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if line == "":
            warnings.append(f"строка {idx + 1}: пустая строка -> нулевое слово (адреса не сдвигаются)")
            words.append(PLACEHOLDER)
            continue
        if line.startswith("[STP]"):
            break    # конец программы, дальше служебный маркер
        words.append(encode_line(line, labels, idx + 1))
    return words

# ---------------------------------------------------------------- вывод
def write_output(words):
    # 8 слов в строке через пробел - как в старой версии
    lines_out = []
    for i in range(0, len(words), 8):
        lines_out.append(" ".join(words[i:i + 8]))
    with open(outputfile, "w", encoding="utf-8") as outfile:
        for l in lines_out:
            print(l, file=outfile)
    for l in lines_out:
        print(l)

def main():
    with open(inputfile, "r", encoding="utf-8") as f:
        lines = f.readlines()
    try:
        words = compile_lines(lines)
    except SyntaxError as e:
        print(f"ОШИБКА: {e}")
        sys.exit(1)
    for w in warnings:
        print("предупреждение:", w)
    write_output(words)
    print(f"\nготово: {len(words)} слов -> {outputfile.name}")

if __name__ == "__main__":
    main()

# 1-я ступень компилятора loGsdk v 0.5: loGlang (execute.lbc.txt) -> мнемоники (dopfile.txt)
# Копия logbscd.py из v 0.4 с исправлениями и новыми командами (сами файлы v 0.4 не трогаются).
#
# Исправления багов v 0.4:
#   - операнды (regmeta/num_meta/mode_meta/ram_meta/...) сбрасываются на каждой строке:
#     больше нет "протекания" переменных между строками;
#   - out "m" &адрес Px: адрес & теперь парсируется (раньше брался от предыдущей raml/ramw
#     или программа падала);
#   - math с оператором работает и при постороннем режиме (math. "r" r1 + r2 r3 -> add,
#     как в статья.txt; раньше такие строки превращались в пустышку non);
#   - отсутствие halt в конце файла больше не роняет компилятор: дописывается hlt + [STP]
#     с предупреждением.
#
# Новые команды языка:
#   math. rA % rB rD  -> mod     math. "m" rX 'k' -> mli (умножить на константу)
#   math. rA & rB rD  -> and     math. "v" rX 'k' -> dvi (разделить на константу)
#   math. rA | rB rD  -> or      math. "l" rX 'k' -> shl (сдвиг влево)
#   math. rA ^ rB rD  -> xor     math. "r" rX 'k' -> shr (сдвиг вправо)
#                               math. "x" rX 'k' -> xin (xor с константой; NOT = xin '-1')
#   call. #метка -> cal (вызов подпрограммы),   ret. -> ret (возврат)
#
# Формат вывода:
#   по умолчанию - старый (add (0)(12)(11)(9)), совместимый со старым эмулятором;
#   флаг --v2    - новый компактный (add(12,11,9), jmp{метка}, [метка]).
# Оба формата понимает 2-я ступень (assembly_compiller.py) и эмулятор-копия из этой папки.

import re
import sys
from pathlib import Path

runfile = Path(__file__).parent

# вход можно переопределить: python logbscd.py [--v2] [input.lbc.txt]
V2 = 1


args = [a for a in sys.argv[1:] if not a.startswith("--")]

inputfile = runfile / 'execute.lbc.txt'

outputfile = runfile / 'dopfile.txt'

outputfile = runfile / 'rmdc' / 'main.txt'
if args:
    outputfile = Path(args[0])

line_number2 = 0
halted = False

pattern_a_multi = r'r(\d+)'
port_pattern = r'P(\d+)'
freenumpatr = r"'([0-9-._]+)'"
modepattrn = r'"([a-z._]+)"'
heshpattrn = r'#([a-zA-Z0-9_]+)'
ram_pattern = r'&(\d+)'
operatorpattern = r'[-+*/%&|^]'

# режимы immediate-арифметики: буква режима -> мнемоника
MATH_MODES = {
    "i": "adi", "d": "sbi",
    "m": "mli", "v": "dvi",
    "l": "shl", "r": "shr", "x": "xin",
}
# операторы регистр-формы: символ -> мнемоника
MATH_OPS = {
    "+": "add", "-": "sub", "*": "mul", "/": "div",
    "%": "mod", "&": "and", "|": "or", "^": "xor",
}

def strip_comment(line):
    """Удаляет комментарий после ';' вне кавычек."""
    in_quote = None
    for idx, ch in enumerate(line):
        if ch in ("'", '"'):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == ';' and in_quote is None:
            return line[:idx]
    return line

# ---------------------------------------------------------------- формирование строк
def outstr(main_str):
    with open(outputfile, 'a', encoding='utf-8') as outfile2:
        print(main_str, file=outfile2)

def fmt(opcode, s2, s3, s4, label=None, arr=None):
    """сборка строки мнемоники в старом или новом формате"""
    if V2:
        main_str = "".join(map(str, [opcode, "(", s2, ",", s3, ",", s4, ")"]))
    else:
        main_str = "".join(map(str, [opcode, " ", "(", 0, ")(", s2, ")(", s3, ")(", s4, ")"]))
    if label is not None:
        main_str += "{" + str(label) + "}"
    if arr is not None:
        main_str += "[" + str(arr) + "]"
    return main_str

def fmt_label(name):
    # объявление метки: занимает слово-пустышку non
    if V2:
        return "[" + str(name) + "]"
    return "".join(map(str, ["non", " ", "(", 0, ")(", 0, ")(", 0, ")(", 0, ")", "[", name, "]"]))

# ---------------------------------------------------------------- шапка файла
with open(outputfile, 'w', encoding='utf-8') as outfile:
    pass

if V2:
    print("sht(0,0,0){SHIFT}")
    outstr("sht(0,0,0){SHIFT}")
else:
    m_str = "".join(map(str, ["sht", " ", "(", 0, ")(", 0, ")(", 0, ")(", 0, ")", "{", "SHIFT", "}"]))
    print(m_str)
    outstr(m_str)

# ---------------------------------------------------------------- компиляция
with open(inputfile, 'r', encoding='utf-8') as file3:
    lines = file3.readlines()

while line_number2 < len(lines):
    encstr2 = strip_comment(lines[line_number2]).strip()
    line_number2 += 1

    # пропускаем пустые строки и комментарии
    if encstr2 == '':
        continue

    func_meta = re.search(r'\w+', encstr2).group()
    print (f"{func_meta}, f_meta")

    # --- разбор операндов (каждый раз заново, ничего не протекает между строками) ---
    regmeta = re.findall(pattern_a_multi, encstr2)
    num_meta = re.findall(freenumpatr, encstr2)
    num_meta = num_meta[0] if num_meta else "0"
    mode_meta = re.findall(modepattrn, encstr2)
    mode_meta = mode_meta[0] if mode_meta else ""
    port_meta = re.search(port_pattern, encstr2)
    port_meta = port_meta.group(1) if port_meta else "0"
    ram_meta = re.search(ram_pattern, encstr2)
    ram_meta = ram_meta.group(1) if ram_meta else "0"
    brh_meta = re.search(r"([$=<>])", encstr2)
    brh_meta = brh_meta.group(1) if brh_meta else ""
    label_meta = re.search(heshpattrn, encstr2)
    label_meta = label_meta.group(1) if label_meta else ""

    # --- служебные команды без операндов ---
    if func_meta == "halt":
        # v 0.5: halt больше не обрывает компиляцию (в v 0.4 всё после halt терялось).
        # После halt могут идти подпрограммы для call/ret; hlt - просто точка останова
        # для исполнителя, а [STP] дописывается один раз в конце файла.
        main_str = "hlt(0,0,0)" if V2 else "hlt (0)(0)(0)(0)"
        print(main_str)
        outstr(main_str)
        halted = True
        continue

    if func_meta == "ret":
        call_mt = regmeta[0] if regmeta else "0"
        main_str = f"ret(0,0,{call_mt})" if V2 else f"ret (0)(0)(0)({call_mt})"
        print(main_str)
        outstr(main_str)
        continue

    if func_meta == "call":
        call_mt = regmeta[0] if regmeta else "0"
        main_str = fmt("cal", 0, 0, call_mt ,label_meta)
        print(main_str)
        outstr(main_str)
        continue

    if func_meta == "label":
        main_str = fmt_label(label_meta)
        print(main_str)
        outstr(main_str)
        continue

    if func_meta == "section":
        main_str = "non(0,0,0)" if V2 else "non (0)(0)(0)(0)"
        print(main_str)
        outstr(main_str)
        continue

    # --- компиляция строки ---
    opcode = "non"
    main_str = None

    if func_meta == "assig":
        # assig. rN 'X' -> ldi
        ldi_meta = regmeta[0] if regmeta else "0"
        main_str = fmt("ldi", ldi_meta, num_meta, ldi_meta)

    if func_meta == "math":
        if mode_meta in MATH_MODES and not re.search(operatorpattern, re.sub(r"'[^']*'", "", encstr2)):
            # immediate-форма: math. "i" rX 'k'
            opcode = MATH_MODES[mode_meta]
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt(opcode, reg1, num_meta, reg1)
        else:
            # регистр-форма: math. rD ? rA rB (или math. "r" rA + rB rD как в статья.txt)
            line_wo_quotes = re.sub(r"'[^']*'", "", encstr2)
            operator_meta = re.search(operatorpattern, line_wo_quotes)
            if operator_meta and len(regmeta) == 3:
                opcode = MATH_OPS.get(operator_meta.group(), "non")
                reg1, reg2, reg3 = regmeta
                main_str = fmt(opcode, reg3, reg2, reg1)
            else:
                print(f"предупреждение: строка {line_number2}:  math не корректен: {encstr2}")

    if func_meta == "go":
        main_str = fmt("jmp", 0, 0, 0, label=label_meta)

    if func_meta == "global":
        reg1 = regmeta[0] if regmeta else 0
        opcode = "gmp"
        main_str = fmt(opcode, 0, 0, reg1, label=mode_meta)

    if func_meta == "push":
            reg1 = regmeta[0] if regmeta else 0
            opcode = "puh"
            main_str = fmt(opcode, 0, 0, reg1)
            
    if func_meta == "pop":
            reg1 = regmeta[0] if regmeta else 0
            opcode = "pop"
            main_str = fmt(opcode, 0, 0, reg1)
            
    if func_meta == "transf":
        reg1 = regmeta[0] if regmeta else "0"
        reg2 = regmeta[1] if len(regmeta) > 1 else "0"
        main_str = fmt("mov", reg2, 0, reg1)

    if func_meta == "if":
        brn_ops = {"=": "brh", "<": "brm", ">": "brp"}
        if brh_meta in brn_ops:
            opcode = brn_ops[brh_meta]
            reg1 = regmeta[0] if regmeta else "0"
            reg2 = regmeta[1] if len(regmeta) > 1 else "0"
            main_str = fmt(opcode, 0, reg2, reg1, label=label_meta)
        if brh_meta == "$":
            opcode = "brn"
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt(opcode, 0, num_meta, reg1, label=label_meta)
        if brh_meta == "":
            main_str = (f" строка: {line_number2}, ошибка: не указан знак сравнения")

    if func_meta == "raml":
        if mode_meta == "r":
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt("lrm", reg1, ram_meta, 0)
        if mode_meta == "m":
            reg1 = regmeta[0] if regmeta else "0"
            reg2 = regmeta[1] if len(regmeta) > 1 else "0"
            main_str = fmt("rlm", reg2, reg1, 0)
        if mode_meta == "":
            main_str = (f" строка: {line_number2}, ошибка: не указан режим работы")
        
        # я перепутал загрузку/запись в память: lrm - запись числа из памяти в регистр,
        # а вот wrm это запись из регистра в память! (комментарий из v 0.4)

    if func_meta == "ramw":
        if mode_meta == "r":
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt("wrm", 0, ram_meta, reg1)
        if mode_meta == "n":
            main_str = fmt("wnm", 0, ram_meta, num_meta)
        if mode_meta == "m":
            reg1 = regmeta[0] if regmeta else "0"
            reg2 = regmeta[1] if len(regmeta) > 1 else "0"
            main_str = fmt("rwm", 0, reg2, reg1)
        if mode_meta == "c":
            arr_symb = re.findall(r'\[(.*?)\]', encstr2)
            arr_str = arr_symb[0].replace("'", "") if arr_symb else ""
            main_str = fmt("wam", 0, ram_meta, 0, arr=arr_str)
        if mode_meta == "":
            main_str = (f" строка: {line_number2}, ошибка: не указан режим работы")

    if func_meta == "out":
        if mode_meta == "r":
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt("orp", 0, reg1, port_meta)
        if mode_meta == "n":
            main_str = fmt("onp", 0, num_meta, port_meta)
        if mode_meta == "m":
            # фикс v 0.5: адрес & парсится прямо здесь, а не берётся от предыдущей команды
            main_str = fmt("omp", 0, ram_meta, port_meta)
        if mode_meta == "":
            main_str = (f" строка: {line_number2}, ошибка: не указан режим работы")

    if func_meta == "input":
        if mode_meta == "r":
            reg1 = regmeta[0] if regmeta else "0"
            main_str = fmt("irp", reg1, 0, port_meta)

    if main_str is None:
        # неизвестная команда -> пустышка (как в v 0.4)
        print(f"предупреждение: строка {line_number2}: неизвестная команда '{func_meta}' -> non")
        main_str = "non(0,0,0)" if V2 else "non (0)(0)(0)(0)"

    print(main_str)
    outstr(main_str)

# фикс v 0.5: раньше отсутствие halt роняло компилятор с IndexError
if not halted:
    print("предупреждение: в конце программы нет halt - дописываю hlt")
    main_str = "hlt(0,0,0)" if V2 else "hlt (0)(0)(0)(0)"
    print(main_str)
    outstr(main_str)
# физический конец файла: маркер для эмулятора и 2-й ступени
print("[STP]")
outstr("[STP]")

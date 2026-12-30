# SPDX-License-Identifier: Apache-2.0
# Writes src/Poke.antt (an instruction that names no X18 does the same whatever X18 holds) and src/Reach.antt (what
# each instruction loads and stores), family by family: `python3 generate.py`.
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src", "Poke.antt")

HEADER = """-- SPDX-License-Identifier: Apache-2.0

-- An instruction that names X18 in no role does the same whatever X18 holds, and leaves it as it was. It is said of
-- the decoded instruction, not of the encoder's words. Written out by the instruction's families.

from Arm64.Decode use
    Instr, Logic, ShiftBy, Sum, Index, Size, adr, adcs, add, adds, and, ands, arithmetic, asrv, bfm, br, branch, branch_if,
    branch_nonzero, casal, ccmp, cfinv, clz, cmeq_2d, cnt_8b, addv_8b, sub_immediate, add_stack, csel, csinc, dup_2d,
    eor, extr, fcmp, fcvt, fcvtzs, fmadd, fmov_to_d, fmov_from_d, fmov_from_s, hint, ldaddal, ldr, ldrsw_literal,
    ldur_q, logic, lslv, lsrv, madd, movk, movz, mrs_nzcv, msr_nzcv, msub, orr, post, pre, rbit, richer, rorv, sbcs,
    sbfm, scvtf, sdiv, shift_by, single, str, stur_q, sub, subs, sum, swpal, ubfm, udiv, umov_d, umulh, unscaled
use Arm64.Decode as Plain
use Arm64.Richer as R
from Arm64.Richer use Place, Richer, after_moving, ahead, before_moving, indexed
from Arm64.Execute use Machine, execute, next_pc, set_bytes, set_registers
from Arm64.State use Registers, with_base, with_pc, with_reg, with_vector
from Prim.Native.Nat use ℕ
from native.Bool use eqb
from std.Bool use Bool, cond, false, true, ◌||◌
from std.Path use ap, fun_ext, refl, ◌∙◌, ◌≡◌
"""

LEMMAS = """
-- `s` with `w` in X18.
unfoldable pub poke : (w : ℕ) → Registers → Registers
poke w s = record s { x = λ other. cond (eqb other 18) w (s.x other) }

pub left : (a b : Bool) → (a || b) ≡ false → a ≡ false
left false b h = refl
left true b h = h

pub right : (a b : Bool) → (a || b) ≡ false → b ≡ false
right false b h = h
right true b h = grind_qf only h

pub sets : (w d v y other : ℕ) → eqb d 18 ≡ false
    → cond (eqb other d) v (cond (eqb other 18) w y) ≡ cond (eqb other 18) w (cond (eqb other d) v y)
sets w d v y other hd = grind_qf only hd

-- A write of another register goes past the change of X18, also with new flags or a new stack pointer.
pub past : (w d v : ℕ) (s : Registers) → eqb d 18 ≡ false
    → with_reg d v (poke w s) ≡ poke w (with_reg d v s)
unfolding poke with_reg
past w d v s hd =
    ap (λ x. record s { x = x }) (fun_ext λ other. sets w d v (s.x other) other hd)

pub past_base : (w d v : ℕ) (s : Registers) → eqb d 18 ≡ false
    → with_base d v (poke w s) ≡ poke w (with_base d v s)
unfolding poke with_base
past_base w d v s hd =
    ap (λ x. record s { x = x; sp = cond (eqb d 31) v s.sp }) (fun_ext λ other. sets w d v (s.x other) other hd)

pub past_flags : (w d v : ℕ) (n z c o : Bool) (s : Registers) → eqb d 18 ≡ false
    → record (with_reg d v (poke w s)) { n = n; z = z; c = c; v = o }
      ≡ poke w (record (with_reg d v s) { n = n; z = z; c = c; v = o })
unfolding poke with_reg
past_flags w d v n z c o s hd =
    ap (λ x. record s { x = x; n = n; z = z; c = c; v = o })
      (fun_ext λ other. sets w d v (s.x other) other hd)

-- A choice of flags goes past it too.
pub past_choice : (w : ℕ) (t n z c o n2 z2 c2 o2 : Bool) (s : Registers)
    → cond t (record (poke w s) { n = n; z = z; c = c; v = o }) (record (poke w s) { n = n2; z = z2; c = c2; v = o2 })
      ≡ poke w (cond t (record s { n = n; z = z; c = c; v = o }) (record s { n = n2; z = z2; c = c2; v = o2 }))
unfolding poke
past_choice w false n z c o n2 z2 c2 o2 s = refl
past_choice w true n z c o n2 z2 c2 o2 s = refl

-- Vector registers written after a base that moved.
pub past_one : (w d v t a : ℕ) (s : Registers) → eqb d 18 ≡ false
    → with_vector t a (with_base d v (poke w s)) ≡ poke w (with_vector t a (with_base d v s))
unfolding poke
past_one w d v t a s hd = ap (λ r. with_vector t a r) (past_base w d v s hd)

pub past_two : (w d v t a u b : ℕ) (s : Registers) → eqb d 18 ≡ false
    → with_vector u b (with_vector t a (with_base d v (poke w s)))
      ≡ poke w (with_vector u b (with_vector t a (with_base d v s)))
unfolding poke
past_two w d v t a u b s hd = ap (λ r. with_vector u b (with_vector t a r)) (past_base w d v s hd)

pub past_pair : (w d v t a u b : ℕ) (s : Registers) → eqb d 18 ≡ false → eqb t 18 ≡ false → eqb u 18 ≡ false
    → with_reg u b (with_reg t a (with_base d v (poke w s))) ≡ poke w (with_reg u b (with_reg t a (with_base d v s)))
past_pair w d v t a u b s hd ht hu =
    ap (λ r. with_reg u b (with_reg t a r)) (past_base w d v s hd)
    ∙ ap (with_reg u b) (past w t a _ ht)
    ∙ past w u b _ hu
"""


def names(fields):
    """The disjunction that says an instruction names X18."""
    if not fields:
        return "false"
    return " || ".join(f"eqb {f} 18" for f in fields) if len(fields) < 2 else (
        f"eqb {fields[0]} 18 || ({names(fields[1:])})")


def lets(fields, used):
    """Takes the fields' own facts out of `h`."""
    out, rest = [], "h"
    for i, f in enumerate(fields):
        tail = fields[i + 1:]
        if tail:
            a, b = f"(eqb {f} 18)", f"({names(tail)})"
            if f in used:
                out.append(f"let h_{f} = left {a} {b} {rest} in")
            if not any(t in used for t in tail):
                break
            out.append(f"let rest_{i} = right {a} {b} {rest} in")
            rest = f"rest_{i}"
        elif f in used:
            out.append(f"let h_{f} = {rest} in")
    return out


# One row: pattern, register fields, and for set_registers a list of (subpattern, reads, proof).
rows = []


def row(pattern, fields, cases, next_reads=(), byte_reads=()):
    rows.append((pattern, fields, cases, next_reads, byte_reads))


def plain(reads, write=None):
    if write is None:
        return reads, "refl"
    return reads, write


def past(d):
    return f"past w {d} _ s h_{d}"


def flags(d):
    return f"past_flags w {d} _ _ _ _ _ s h_{d}"


# Instr, by family.
for op in ["and", "orr", "eor"]:
    row(f"logic {op} d n m", ["d", "n", "m"], (["n", "m"], past("d")))
row("logic ands d n m", ["d", "n", "m"], (["n", "m"], flags("d")))
for op in ["add", "sub"]:
    row(f"sum {op} d n m", ["d", "n", "m"], (["n", "m"], past("d")))
for op in ["adds", "subs", "adcs", "sbcs"]:
    row(f"sum {op} d n m", ["d", "n", "m"], (["n", "m"], flags("d")))
for op in ["lslv", "lsrv", "asrv", "rorv"]:
    row(f"shift_by {op} d n m", ["d", "n", "m"], (["n", "m"], past("d")))
for op in ["madd", "msub"]:
    row(f"{op} d n m a", ["d", "n", "m", "a"], (["n", "m", "a"], past("d")))
for op in ["umulh", "sdiv", "udiv"]:
    row(f"{op} d n m", ["d", "n", "m"], (["n", "m"], past("d")))
for op in ["csel", "csinc"]:
    row(f"{op} d n m condition", ["d", "n", "m"], (["n", "m"], past("d")))
for op in ["clz", "rbit"]:
    row(f"{op} d n", ["d", "n"], (["n"], past("d")))
row("extr d n m low", ["d", "n", "m"], (["n", "m"], past("d")))
row("movz d imm16 part", ["d"], ([], past("d")))
row("movk d imm16 part", ["d"], (["d"], past("d")))
for op in ["ubfm", "sbfm"]:
    row(f"{op} d n imms", ["d", "n"], (["n"], past("d")))
row("bfm d n imms", ["d", "n"], (["d", "n"], past("d")))
load = "past w t _ s h_t"
row("ldr size unscaled t n imm9", ["t", "n"], (["n"], load), byte_reads=())
for index in ["post", "pre"]:
    row(f"ldr size {index} t n imm9", ["t", "n"], (["n"], "ap (with_reg t _) (past_base w n _ s h_n) ∙ past w t _ _ h_t"))
row("str size unscaled t n imm9", ["t", "n"], ([], "refl"), byte_reads=["n", "t"])
for index in ["post", "pre"]:
    row(f"str size {index} t n imm9", ["t", "n"], (["n"], "past_base w n _ s h_n"),
        byte_reads=["n", "t"])
row("ldrsw_literal t imm19", ["t"], ([], past("t")))
row("adr d imm21", ["d"], ([], past("d")))
row("branch imm26", [], ([], "refl"))
row("branch_if condition imm19", [], ([], "refl"))
row("br n", ["n"], ([], "refl"), next_reads=["n"])
row("branch_nonzero t imm19", ["t"], ([], "refl"), next_reads=["t"])
row("sub_immediate d n imm12", ["d", "n"], (["n"], past("d")))
row("ccmp n m condition nzcv", ["n", "m"], (["n", "m"], "past_choice w _ _ _ _ _ _ _ _ _ s"))
row("cfinv", [], ([], "refl"))
row("swpal size own t n", ["own", "t", "n"], (["n"], past("t")), byte_reads=["n", "own"])
row("ldaddal size own t n", ["own", "t", "n"], (["n"], past("t")), byte_reads=["n", "own"])
row("casal size own t n", ["own", "t", "n"], (["n"], past("own")), byte_reads=["n", "own", "t"])
row("hint", [], ([], "refl"))
row("ldur_q t n imm9", ["n"], (["n"], "refl"))
row("stur_q t n imm9", ["n"], ([], "refl"), byte_reads=["n"])
for p in ["cmeq_2d d n m", "dup_2d d n", "cnt_8b d n", "addv_8b d n", "arithmetic op f d n m",
          "single op f d n", "fmadd f d n m a", "fcmp f n m", "fcvt to d n"]:
    row(p, [], ([], "refl"))
row("umov_d d n half", ["d"], ([], past("d")))
row("scvtf f d n", ["n"], (["n"], "refl"))
row("fcvtzs f d n", ["d"], ([], past("d")))
row("mrs_nzcv t", ["t"], ([], past("t")))
row("msr_nzcv t", ["t"], (["t"], "refl"))
row("fmov_to_d d n", ["n"], (["n"], "refl"))
for op in ["fmov_from_d", "fmov_from_s"]:
    row(f"{op} d n", ["d"], ([], past("d")))
row("add_stack d n imm12", ["d", "n"], (["n"], "past_base w d _ s h_d"))

# Richer, by family.


def rich(pattern, fields, reads, proof, next_reads=(), byte_reads=()):
    row(f"richer ({pattern})", fields, (reads, proof), next_reads, byte_reads)


for op in ["and", "orr", "eor"]:
    rich(f"R.bitwise wide R.Bitwise.{op} flips kind amount d n m", ["d", "n", "m"], ["n", "m"], past("d"))
    rich(f"R.bitwise_constant wide R.Bitwise.{op} value d n", ["d", "n"], ["n"], past("d"))
rich("R.bitwise wide R.Bitwise.ands flips kind amount d n m", ["d", "n", "m"], ["n", "m"], flags("d"))
rich("R.bitwise_constant wide R.Bitwise.ands value d n", ["d", "n"], ["n"], flags("d"))
for sets_ in ["false", "true"]:
    end = flags("d") if sets_ == "true" else past("d")
    rich(f"R.sum wide subtracts {sets_} kind amount d n m", ["d", "n", "m"], ["n", "m"], end)
    rich(f"R.sum_of_half wide subtracts {sets_} signed d n m", ["d", "n", "m"], ["n", "m"], end)
    rich(f"R.sum_constant wide subtracts {sets_} value d n", ["d", "n"], ["n"], end)
    rich(f"R.sum_carry wide subtracts {sets_} d n m", ["d", "n", "m"], ["n", "m"], end)
rich("R.move_wide wide R.MoveWide.movk value part d", ["d"], ["d"], past("d"))
for op in ["movz", "movn"]:
    rich(f"R.move_wide wide R.MoveWide.{op} value part d", ["d"], [], past("d"))
rich("R.field wide R.Field.bfm immr imms d n", ["d", "n"], ["d", "n"], past("d"))
for op in ["ubfm", "sbfm"]:
    rich(f"R.field wide R.Field.{op} immr imms d n", ["d", "n"], ["n"], past("d"))
rich("R.extract wide low d n m", ["d", "n", "m"], ["n", "m"], past("d"))
rich("R.shift_by wide op d n m", ["d", "n", "m"], ["n", "m"], past("d"))
rich("R.product wide subtracts d n m a", ["d", "n", "m", "a"], ["n", "m", "a"], past("d"))
rich("R.long_product signed d n m a", ["d", "n", "m", "a"], ["n", "m", "a"], past("d"))
rich("R.high_product signed d n m", ["d", "n", "m"], ["n", "m"], past("d"))
rich("R.quotient wide signed d n m", ["d", "n", "m"], ["n", "m"], past("d"))
rich("R.turn wide op d n", ["d", "n"], ["n"], past("d"))
rich("R.select wide flips increments condition d n m", ["d", "n", "m"], ["n", "m"], past("d"))
rich("R.compare_constant wide value condition nzcv n", ["n"], ["n"], "past_choice w _ _ _ _ _ _ _ _ _ s")
rich("R.set_flags shift mask n", ["n"], ["n"], "refl")
rich("R.page_address imm21 d", ["d"], [], past("d"))
rich("R.call imm26", [], [], "past w 30 _ s refl")
rich("R.call_register n", ["n"], [], "past w 30 _ s refl", next_reads=["n"])
rich("R.return n", ["n"], [], "refl", next_reads=["n"])
rich("R.branch_zero wide imm19 t", ["t"], [], "refl", next_reads=["t"])
rich("R.branch_bit is_set place imm14 t", ["t"], [], "refl", next_reads=["t"])
rich("R.prefetch", [], [], "refl")

# Loads and stores, by where the address comes from.
PLACES = [("ahead n offset", ["n"], False), ("before_moving n offset", ["n"], True),
          ("after_moving n offset", ["n"], True), ("indexed n m shift", ["n", "m"], False)]
for place, regs, moving in PLACES:
    base = "past_base w n _ s h_n"
    rich(f"R.moves R.Transfer.store log ({place}) t", regs + ["t"], regs if moving else [],
         base if moving else "refl", byte_reads=regs + ["t"])
    for op in ["load", "load_signed", "load_signed_32"]:
        proof = f"ap (with_reg t _) ({base}) ∙ past w t _ _ h_t" if moving else "past w t _ s h_t"
        rich(f"R.moves R.Transfer.{op} log ({place}) t", regs + ["t"], regs, proof)
    rich(f"R.moves_vector true log ({place}) t", regs, regs, "past_one w n _ _ _ s h_n" if moving else "refl")
    rich(f"R.moves_vector false log ({place}) t", regs, regs if moving else [], base if moving else "refl",
         byte_reads=regs)
    two = "past_pair w n _ t _ u _ s h_n h_t h_u" if moving else "ap (with_reg u _) (past w t _ s h_t) ∙ past w u _ _ h_u"
    rich(f"R.pair true ({place}) t u", regs + ["t", "u"], regs, two)
    rich(f"R.pair false ({place}) t u", regs + ["t", "u"], regs if moving else [], base if moving else "refl",
         byte_reads=regs + ["t", "u"])
    rich(f"R.pair_vector true ({place}) t u", regs, regs,
         "past_two w n _ _ _ _ _ s h_n" if moving else "refl")
    rich(f"R.pair_vector false ({place}) t u", regs, regs if moving else [], base if moving else "refl",
         byte_reads=regs)

rich("R.load_acquire log t n", ["t", "n"], ["n"], past("t"))
rich("R.store_release log t n", ["t", "n"], [], "refl", byte_reads=["n", "t"])
rich("R.compare_floats_if f condition nzcv n m", [], [], "past_choice w _ _ _ _ _ _ _ _ _ s")
rich("R.float_of_int wide f d n", ["n"], ["n"], "refl")
rich("R.int_of_float wide f d n", ["d"], [], past("d"))
rich("R.float_of_word d n", ["n"], ["n"], "refl")
for p in ["R.lanewise all op log d n m", "R.add_pairs d n m", "R.shuffle_table d n m", "R.add_long_pairs log d n",
          "R.shuffle op log d n m", "R.whole_not d n", "R.reverse_words d n", "R.cut upper op log d n",
          "R.long upper signed log d n m", "R.grow upper signed log d n", "R.shift_left log amount d n",
          "R.shift_right log amount d n", "R.shift_right_signed log amount d n", "R.repeat log from d n",
          "R.put_lane log to from d n", "R.join_at skip d n m", "R.fill all log value d", "R.sum_halves d n",
          "R.floats op f d n m", "R.fused_floats f d n m", "R.float_alone op f d n", "R.widen_floats d n",
          "R.narrow_floats d n", "R.barrier", "R.flags_of_floats", "R.equal_floats f d n m"]:
    rich(p, [], [], "refl")
for op in ["and", "orr", "eor", "bic", "bsl"]:
    rich(f"R.whole all R.Whole.{op} d n m", [], [], "refl")
for op in ["abs", "neg"]:
    rich(f"R.alone R.Alone.{op} log d n", [], [], "refl")
rich("R.repeat_word d n", ["n"], ["n"], "refl")
rich("R.take_half d n", ["d"], [], past("d"))
rich("R.sum_constant_at subtracts false value d n", ["d", "n"], ["n"], "past_base w d _ s h_d")
rich("R.sum_constant_at subtracts true value d n", ["d", "n"], ["n"], flags("d"))
rich("R.sum_extended subtracts false extension amount d n m", ["d", "n", "m"], ["n", "m"], "past_base w d _ s h_d")
rich("R.sum_extended subtracts true extension amount d n m", ["d", "n", "m"], ["n", "m"], flags("d"))

# names_18, from the same table: one clause per family's register fields.
seen = []
for pattern, fields, *_ in rows:
    seen.append((pattern, fields))

out = [HEADER, LEMMAS]
out.append("\n-- Whether it names X18: reads or writes it, as data or as part of an address.\n"
           "pub names_18 : Instr → Bool")
for pattern, fields in seen:
    out.append(f"names_18 ({pattern}) = {names(fields)}")

theorems = [
    ("registers", "set_registers i bytes (poke w s) ≡ poke w (set_registers i bytes s)", "bytes s"),
    ("goes_on", "next_pc i (poke w s) ≡ next_pc i s", "s"),
    ("writes", "set_bytes i (poke w s) bytes ≡ set_bytes i s bytes", "bytes s"),
]
for name, claim, extra in theorems:
    types = "(bytes : ℕ → ℕ) (s : Registers)" if extra == "bytes s" else "(s : Registers)"
    out.append(f"\npub {name} : (w : ℕ) {types} (i : Instr) → names_18 i ≡ false\n    → {claim}\n"
               f"unfolding names_18 poke")
    for pattern, fields, (reads, proof), next_reads, byte_reads in rows:
        used_reads = {"registers": list(reads), "goes_on": list(next_reads), "writes": list(byte_reads)}[name]
        end = proof if name == "registers" else "refl"
        used = set(used_reads)
        for f in fields:
            if f"h_{f}" in end.split() or end.endswith(f"h_{f}") or f"h_{f})" in end:
                used.add(f)
        body = lets(fields, used)
        if used_reads:
            seen_reads = []
            for r in used_reads:
                if r not in seen_reads:
                    seen_reads.append(r)
            body.append("rw (" + ", ".join(f"h_{r}" for r in seen_reads) + f") ({end})")
        else:
            body.append(end)
        head = f"{name} w {extra} ({pattern}) h ="
        out.append(head + ("\n    " + "\n    ".join(body)))

open(OUT, "w").write("\n".join(out) + "\n")
print(len(rows), "families")

with open(OUT, "a") as f:
    f.write('''
-- ## The step

unfoldable pub poked : (w : ℕ) → Machine → Machine
poked w m = record { registers = poke w m.registers; bytes = m.bytes }

-- An instruction that names no X18 leaves what stands in X18 there, and does the rest as with anything else in it.
pub unnamed : (w : ℕ) (i : Instr) (m : Machine) → names_18 i ≡ false
    → execute i (poked w m) ≡ poked w (execute i m)
unfolding poked poke
unnamed w i m h =
    ap (λ to. record {
         registers = with_pc to (set_registers i m.bytes (poke w m.registers));
         bytes = set_bytes i (poke w m.registers) m.bytes;
       }) (goes_on w m.registers i h)
    ∙ ap (λ r. record {
           registers = with_pc (next_pc i m.registers) r;
           bytes = set_bytes i (poke w m.registers) m.bytes;
         }) (registers w m.bytes m.registers i h)
    ∙ ap (λ bytes. record {
           registers = with_pc (next_pc i m.registers) (poke w (set_registers i m.bytes m.registers));
           bytes = bytes;
         }) (writes w m.bytes m.registers i h)
''')

# ## What each instruction loads and stores


def split(pattern):
    """The constructor, the transfer, the place and the registers of a row."""
    words = pattern.replace("(", " ").replace(")", " ").split()
    place = None
    for p, _, _ in PLACES:
        if f"({p})" in pattern:
            place = f"({p})"
    return words, place


def accesses(pattern):
    """(loads, stores, how set_registers is made of the loads, stored values)."""
    words, place = split(pattern)
    head = words[0]
    at = f"(address_of {place} s)"
    if head == "ldr":
        a = f"(access_address {words[2]} n imm9 s)"
        return [(a, "(byte_count size)")], [], "one", []
    if head == "str":
        a = f"(access_address {words[2]} n imm9 s)"
        return [], [(a, "(byte_count size)", "(reg s t)")], None, []
    if head == "ldrsw_literal":
        return [("(wrap (s.pc + signed 21 (4 * imm19)))", "4")], [], "one", []
    if head == "ldur_q":
        return [("(access_address unscaled n imm9 s)", "16")], [], "one", []
    if head == "stur_q":
        return [], [("(access_address unscaled n imm9 s)", "16", "(vector s t)")], None, []
    if head in ("swpal", "ldaddal", "casal"):
        value = {"swpal": "(reg s own)", "casal": "(reg s t)", "ldaddal": None}[head]
        return [("(base s n)", "(byte_count size)")], [("(base s n)", "(byte_count size)", value)], "one", [head]
    if head != "richer":
        return [], [], None, []
    op = words[1]
    if op == "R.moves":
        if words[2] == "R.Transfer.store":
            return [], [(at, "(2 ^ log)", "(reg s t)")], None, []
        return [(at, "(2 ^ log)")], [], "one", []
    if op == "R.moves_vector":
        if words[2] == "true":
            return [(at, "(2 ^ log)")], [], "one", []
        return [], [(at, "(2 ^ log)", "(vector s t)")], None, []
    if op == "R.load_acquire":
        return [("(base s n)", "(2 ^ log)")], [], "one", []
    if op == "R.store_release":
        return [], [("(base s n)", "(2 ^ log)", "(reg s t)")], None, []
    if op in ("R.pair", "R.pair_vector"):
        size, value = ("8", "reg") if op == "R.pair" else ("16", "vector")
        second = f"(({at[1:-1]} + {size}) % 2 ^ 64)"
        if words[2] == "true":
            return [(at, size), (second, size)], [], "two", []
        return [], [(at, size, f"({value} s t)"), (second, size, f"({value} s u)")], None, []
    return [], [], None, []


def around(pattern):
    """What set_registers does with the loaded value `v`, or the two `v` and `v2`."""
    words, place = split(pattern)
    head = words[0]
    if head == "ldr":
        return f"with_reg t v (indexed_base {words[2]} n imm9 s)"
    if head == "ldrsw_literal":
        return "with_reg t (signed 32 v) s"
    if head == "ldur_q":
        return "with_vector t v s"
    if head in ("swpal", "ldaddal"):
        return "with_reg t v s"
    if head == "casal":
        return "with_reg own v s"
    op = words[1]
    if op == "R.moves":
        return f"with_reg t (loaded R.Transfer.{words[2].split('.')[-1]} log v) (moves_base {place} s)"
    if op == "R.moves_vector":
        return f"with_vector t v (moves_base {place} s)"
    if op == "R.load_acquire":
        return "with_reg t v s"
    put = "with_reg" if op == "R.pair" else "with_vector"
    return f"{put} u v2 ({put} t v (moves_base {place} s))"


def spans(items):
    return "[ " + ", ".join(f"span {i[0]} {i[1]}" for i in items) + " ]" if items else "[]"


REACH_HEADER = """-- SPDX-License-Identifier: Apache-2.0

-- What each instruction loads and stores. Its registers depend on memory only through what it loads, a byte that it
-- stores depends only on that byte and on what it loads, and what it doesn't store stays. Written out by families.

from Arm64.Decode use
    Instr, Logic, ShiftBy, Sum, adr, adcs, add, adds, and, ands, arithmetic, asrv, bfm, br, branch, branch_if,
    branch_nonzero, casal, ccmp, cfinv, clz, cmeq_2d, cnt_8b, addv_8b, sub_immediate, add_stack, csel, csinc, dup_2d,
    eor, extr, fcmp, fcvt, fcvtzs, fmadd, fmov_to_d, fmov_from_d, fmov_from_s, hint, ldaddal, ldr, ldrsw_literal,
    ldur_q, logic, lslv, lsrv, madd, movk, movz, mrs_nzcv, msr_nzcv, msub, orr, post, pre, rbit, richer, rorv, sbcs,
    sbfm, scvtf, sdiv, shift_by, single, str, stur_q, sub, subs, sum, swpal, ubfm, udiv, umov_d, umulh, unscaled
use Arm64.Richer as R
from Arm64.Richer use Place, Richer, after_moving, ahead, before_moving, indexed
from Arm64.Execute use
    access_address, byte_count, indexed_base, load, set_bytes, set_registers, signed, stored, wrap
use Arm64.RicherRuns as Runs
from Arm64.RicherRuns use address_of, load_bytes, loaded, moves_base
from Arm64.State use Registers, base, reg, vector, with_reg, with_vector
from Prim.Native.Nat use ℕ, suc, zero, ◌%◌, ◌*◌, ◌+◌, ◌/◌, ◌<◌, ◌^◌
from native.Bool use eqb
from std.Bool use Bool, cond, false, true
from std.List use List, [], ◌∷◌
from std.Path use ap, refl, sym, ◌∙◌, ◌≡◌
"""

REACH_LEMMAS = """
pub record Span : Type 0 where
  pub at : ℕ
  pub count : ℕ

unfoldable pub span : (at count : ℕ) → Span
span at count = record { at = at; count = count }

-- The two memories hold the same in the span.
unfoldable pub Alike : (bytes others : ℕ → ℕ) → Span → Type 0
Alike bytes others it = (j : ℕ) → j < it.count → bytes (it.at + j) ≡ others (it.at + j)

-- The address is not in the span.
unfoldable pub Apart : (address : ℕ) → Span → Type 0
Apart address it = (j : ℕ) → j < it.count → eqb address (it.at + j) ≡ false

pub record Both (first second : Type 0) : Type 0 where
  pub here : first
  pub there : second

pub record Nothing : Type 0 where

unfoldable pub Agrees : (bytes others : ℕ → ℕ) → List Span → Type 0
Agrees bytes others [] = Nothing
Agrees bytes others (it ∷ rest) = Both (Alike bytes others it) (Agrees bytes others rest)

unfoldable pub Misses : (address : ℕ) → List Span → Type 0
Misses address [] = Nothing
Misses address (it ∷ rest) = Both (Apart address it) (Misses address rest)

pub at_zero : (a : ℕ) → a + 0 ≡ a
at_zero a = omega

pub shifted_by : (a j : ℕ) → a + 1 + j ≡ a + suc j
shifted_by a j = omega

pub first_of : (n : ℕ) → 0 < suc n
first_of n = omega

pub next_of : (j n : ℕ) → j < n → suc j < suc n
next_of j n h = omega

pub tail : (bytes others : ℕ → ℕ) (a n : ℕ) → Alike bytes others (span a (suc n))
    → Alike bytes others (span (a + 1) n)
unfolding Alike span
tail bytes others a n h = λ j inside.
    ap bytes (shifted_by a j) ∙ h (suc j) (next_of j n inside) ∙ ap others (sym (shifted_by a j))

pub head : (bytes others : ℕ → ℕ) (a n : ℕ) → Alike bytes others (span a (suc n)) → bytes a ≡ others a
unfolding Alike span
head bytes others a n h = ap bytes (sym (at_zero a)) ∙ h 0 (first_of n) ∙ ap others (at_zero a)

pub rest_apart : (x a n : ℕ) → Apart x (span a (suc n)) → Apart x (span (a + 1) n)
unfolding Apart span
rest_apart x a n h = λ j inside. ap (eqb x) (shifted_by a j) ∙ h (suc j) (next_of j n inside)

pub not_first : (x a n : ℕ) → Apart x (span a (suc n)) → eqb x a ≡ false
unfolding Apart span
not_first x a n h = ap (eqb x) (sym (at_zero a)) ∙ h 0 (first_of n)
"""

for suffix, load, store in [("", "load", "stored"), ("_r", "load_bytes", "Runs.stored")]:
    REACH_LEMMAS += f"""
pub load_same{suffix} : (n a : ℕ) (bytes others : ℕ → ℕ) → Alike bytes others (span a n)
    → {load} n a bytes ≡ {load} n a others
unfolding {load}
load_same{suffix} zero a bytes others h = refl
load_same{suffix} (suc n) a bytes others h =
    ap (λ v. v % 256 + 256 * {load} n (a + 1) bytes) (head bytes others a n h)
    ∙ ap (λ v. others a % 256 + 256 * v) (load_same{suffix} n (a + 1) bytes others (tail bytes others a n h))

pub stored_same{suffix} : (n a word : ℕ) (bytes others : ℕ → ℕ) (x : ℕ) → bytes x ≡ others x
    → {store} n a word bytes x ≡ {store} n a word others x
unfolding {store}
stored_same{suffix} zero a word bytes others x h = h
stored_same{suffix} (suc n) a word bytes others x h =
    ap (λ v. cond (eqb x a) (word % 256) v) (stored_same{suffix} n (a + 1) (word / 256) bytes others x h)

pub stored_apart{suffix} : (n a word : ℕ) (bytes : ℕ → ℕ) (x : ℕ) → Apart x (span a n)
    → {store} n a word bytes x ≡ bytes x
unfolding {store}
stored_apart{suffix} zero a word bytes x h = refl
stored_apart{suffix} (suc n) a word bytes x h =
    ap (λ t. cond t (word % 256) ({store} n (a + 1) (word / 256) bytes x)) (not_first x a n h)
    ∙ stored_apart{suffix} n (a + 1) (word / 256) bytes x (rest_apart x a n h)
"""

REACH_LEMMAS += """
pub casal_apart : (t : Bool) (n a word : ℕ) (bytes : ℕ → ℕ) (x : ℕ) → Apart x (span a n)
    → cond t (stored n a word bytes) bytes x ≡ bytes x
casal_apart false n a word bytes x h = refl
casal_apart true n a word bytes x h = stored_apart n a word bytes x h

pub casal_same : (t : Bool) (n a word : ℕ) (bytes others : ℕ → ℕ) (x : ℕ) → bytes x ≡ others x
    → cond t (stored n a word bytes) bytes x ≡ cond t (stored n a word others) others x
casal_same false n a word bytes others x h = h
casal_same true n a word bytes others x h = stored_same n a word bytes others x h
"""

out = [REACH_HEADER, REACH_LEMMAS]
for name, pick in [("loads_of", 0), ("stores_of", 1)]:
    out.append(f"\npub {name} : Instr → Registers → List Span")
    for pattern, *_ in rows:
        out.append(f"{name} ({pattern}) s = {spans(accesses(pattern)[pick])}")

# Registers depend on memory only through the loads.
out.append("\npub loaded_same : (bytes others : ℕ → ℕ) (s : Registers) (i : Instr) → Agrees bytes others (loads_of i s)\n"
           "    → set_registers i bytes s ≡ set_registers i others s\n"
           "unfolding loads_of Agrees span")
for pattern, *_ in rows:
    loads = accesses(pattern)[0]
    head = f"loaded_same bytes others s ({pattern}) h ="
    if not loads:
        out.append(f"{head} refl")
        continue
    load, suffix = ("load_bytes", "_r") if pattern.startswith("richer") else ("load", "")
    (a, n), body = loads[0], around(pattern)
    if len(loads) == 1:
        out.append(f"{head}\n    ap (λ v. {body}) (load_same{suffix} {n} {a} bytes others h.here)")
    else:
        b, m = loads[1]
        first = body.replace(" v2 ", f" ({load} {m} {b} bytes) ")
        second = body.replace(" v (moves_base", f" ({load} {n} {a} others) (moves_base")
        out.append(f"{head}\n    ap (λ v. {first}) (load_same{suffix} {n} {a} bytes others h.here)\n"
                   f"    ∙ ap (λ v2. {second}) (load_same{suffix} {m} {b} bytes others h.there.here)")

# A stored byte depends only on the byte that was there and on the loads.
out.append("\npub stored_alike : (bytes others : ℕ → ℕ) (s : Registers) (x : ℕ) (i : Instr)\n"
           "    → Agrees bytes others (loads_of i s) → bytes x ≡ others x\n"
           "    → set_bytes i s bytes x ≡ set_bytes i s others x\n"
           "unfolding loads_of Agrees span")
for pattern, *_ in rows:
    loads, stores = accesses(pattern)[:2]
    words = split(pattern)[0]
    suffix = "_r" if pattern.startswith("richer") else ""
    head = f"stored_alike bytes others s x ({pattern}) h same ="
    if not stores:
        out.append(f"{head} same")
    elif words[0] == "casal":
        a, n, value = stores[0]
        out.append(f"{head}\n    ap (λ v. cond (eqb v (reg s own % 256 ^ byte_count size)) (stored {n} {a} {value} bytes) bytes x)\n"
                   f"      (load_same {n} {a} bytes others h.here)\n"
                   f"    ∙ casal_same _ {n} {a} {value} bytes others x same")
    elif words[0] == "ldaddal":
        a, n, _ = stores[0]
        out.append(f"{head}\n    ap (λ v. stored {n} {a} (v + reg s own) bytes x) (load_same {n} {a} bytes others h.here)\n"
                   f"    ∙ stored_same {n} {a} _ bytes others x same")
    elif len(stores) == 1:
        a, n, value = stores[0]
        out.append(f"{head} stored_same{suffix} {n} {a} {value} bytes others x same")
    else:
        (a, n, v), (b, m, u) = stores
        store = "Runs.stored"
        out.append(f"{head}\n    stored_same_r {m} {b} {u} ({store} {n} {a} {v} bytes) ({store} {n} {a} {v} others) x\n"
                   f"      (stored_same_r {n} {a} {v} bytes others x same)")

# What it doesn't store stays.
out.append("\npub untouched : (bytes : ℕ → ℕ) (s : Registers) (x : ℕ) (i : Instr) → Misses x (stores_of i s)\n"
           "    → set_bytes i s bytes x ≡ bytes x\n"
           "unfolding stores_of Misses span")
for pattern, *_ in rows:
    stores = accesses(pattern)[1]
    words = split(pattern)[0]
    suffix = "_r" if pattern.startswith("richer") else ""
    head = f"untouched bytes s x ({pattern}) h ="
    if not stores:
        out.append(f"{head} refl")
    elif words[0] == "casal":
        a, n, value = stores[0]
        out.append(f"{head} casal_apart _ {n} {a} {value} bytes x h.here")
    elif words[0] == "ldaddal":
        a, n, _ = stores[0]
        out.append(f"{head} stored_apart {n} {a} _ bytes x h.here")
    elif len(stores) == 1:
        a, n, value = stores[0]
        out.append(f"{head} stored_apart{suffix} {n} {a} {value} bytes x h.here")
    else:
        (a, n, v), (b, m, u) = stores
        out.append(f"{head}\n    stored_apart_r {m} {b} {u} (Runs.stored {n} {a} {v} bytes) x h.there.here\n"
                   f"    ∙ stored_apart_r {n} {a} {v} bytes x h.here")

open(OUT.replace("Poke", "Reach"), "w").write("\n".join(out) + "\n")

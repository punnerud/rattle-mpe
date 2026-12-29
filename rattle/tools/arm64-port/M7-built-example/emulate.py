# A small emulator of the arm64 words that the baseline generator writes, to find the path of a built program. It is a
# tool for finding the schedule's data, not a proof: the data is checked in AnTT.
#   python3 emulate.py PROGRAM TRACE
import sys, macho

M = (1 << 64) - 1

class Machine:
    def __init__(self, path):
        self.file = macho.MachO(path)
        self.pages = {}
        for name, vmaddr, vmsize, fileoff, filesize in self.file.segments:
            if name != '__PAGEZERO':
                self.write_bytes(vmaddr, self.file.data[fileoff:fileoff + filesize])
        self.names = {}
        for i, (address, name) in enumerate(sorted(self.file.binds.items())):
            fake = 0xF000000000 + 16 * i
            self.store(address, fake, 8)
            self.names[fake] = name
        self.next_map = 0x200000000
        self.threads = []

    def page(self, a):
        p = self.pages.get(a >> 12)
        if p is None:
            p = self.pages[a >> 12] = bytearray(4096)
        return p

    def write_bytes(self, a, bs):
        for i, b in enumerate(bs):
            self.page(a + i)[(a + i) & 4095] = b

    def load(self, a, n):
        return int.from_bytes(bytes(self.page(a + i)[(a + i) & 4095] for i in range(n)), 'little')

    def store(self, a, v, n):
        self.write_bytes(a, (v & ((1 << (8 * n)) - 1)).to_bytes(n, 'little'))

def sx(v, bits):
    return v - (1 << bits) if v >> (bits - 1) & 1 else v

def ror(v, r, size):
    r %= size
    return ((v >> r) | (v << (size - r))) & ((1 << size) - 1)

def bit_masks(n, imms, immr, size):
    length = ((n << 6) | (~imms & 63)).bit_length() - 1
    esize = 1 << length
    levels = esize - 1
    s, r = imms & levels, immr & levels
    welem = (1 << (s + 1)) - 1
    d = (s - r) & levels
    telem = (1 << (d + 1)) - 1
    wmask = tmask = 0
    for i in range(0, size, esize):
        wmask |= ror(welem, r, esize) << i
        tmask |= telem << i
    return wmask, tmask

def add_flags(a, b, carry, size):
    mask = (1 << size) - 1
    total = a + b + carry
    r = total & mask
    n = r >> (size - 1)
    z = int(r == 0)
    c = int(total > mask)
    v = int(sx(a, size) + sx(b, size) + carry != sx(r, size))
    return r, (n, z, c, v)

class Thread:
    def __init__(self, m, pc, sp, x0=0):
        self.m, self.pc, self.sp = m, pc, sp
        self.x = [0] * 31
        self.x[0] = x0
        self.nzcv = (0, 0, 0, 0)
        self.v = [0] * 32
        self.done = False

    def r(self, i, sp=False):
        if i == 31:
            return self.sp if sp else 0
        return self.x[i]

    def w(self, i, v, size=64, sp=False):
        v &= (1 << size) - 1
        if i == 31:
            if sp:
                self.sp = v
        else:
            self.x[i] = v

    def cond(self, c):
        n, z, cy, v = self.nzcv
        r = [z, cy, n, v, int(cy and not z), int(n == v), int(n == v and not z), 1][c >> 1]
        return (not r) if c & 1 and c != 15 else bool(r)

    def step(self):
        m, pc = self.m, self.pc
        i = m.load(pc, 4)
        nxt = pc + 4
        sf = i >> 31
        size = 64 if sf else 32
        rd, rn, rm = i & 31, (i >> 5) & 31, (i >> 16) & 31
        mask = (1 << size) - 1
        if i in (0xD503201F, 0xD5033BBF, 0xD50339BF, 0xD503305F, 0xD503233F, 0xD50323BF):
            pass
        elif (i & 0xFFFFFC00) == 0x9E670000:
            self.v[rd] = self.r(rn)
        elif (i & 0xFFFFFC00) == 0x9E660000:
            self.w(rd, self.v[rn] & M)
        elif (i & 0xFFFFFC00) == 0x0E205800:  # CNT .8B
            self.v[rd] = int.from_bytes(bytes(bin(b).count('1') for b in (self.v[rn] & M).to_bytes(8, 'little')), 'little')
        elif (i & 0xFFFFFC00) == 0x0E31B800:  # ADDV B, .8B
            self.v[rd] = sum((self.v[rn] & M).to_bytes(8, 'little')) & 255
        elif (i & 0xFFFFFC00) == 0x4E080400:  # DUP .2D
            self.v[rd] = (self.v[rn] & M) * ((1 << 64) | 1)
        elif (i & 0xFFFFFC00) == 0x4E080C00:  # DUP .2D from X
            self.v[rd] = self.r(rn) * ((1 << 64) | 1)
        elif (i & 0x3E000000) == 0x3C000000:  # LDR/STR of a SIMD register
            sz, opc = i >> 30, (i >> 22) & 3
            n = 16 if opc >= 2 else 1 << sz
            base = self.r(rn, True)
            write_back = None
            if (i >> 24) & 1:
                a = base + ((i >> 10) & 0xFFF) * n
            elif (i >> 21) & 1:
                v = self.r(rm)
                a = base + (v << ((4 if opc >= 2 else sz) if (i >> 12) & 1 else 0))
            else:
                imm = sx((i >> 12) & 0x1FF, 9)
                mode = (i >> 10) & 3
                a = base if mode == 1 else base + imm
                if mode in (1, 3):
                    write_back = base + imm
            a &= M
            if opc & 1:
                self.v[rd] = m.load(a, n)
            else:
                m.store(a, self.v[rd], n)
            if write_back is not None:
                self.w(rn, write_back, 64, sp=True)
        elif (i & 0x3E000000) == 0x2C000000:  # LDP/STP of SIMD registers
            n = 4 << (i >> 30)
            mode = (i >> 23) & 7
            imm = sx((i >> 15) & 0x7F, 7) * n
            base = self.r(rn, True)
            a = base if mode == 1 else base + imm
            rt2 = (i >> 10) & 31
            if (i >> 22) & 1:
                self.v[rd], self.v[rt2] = m.load(a, n), m.load(a + n, n)
            else:
                m.store(a, self.v[rd], n)
                m.store(a + n, self.v[rt2], n)
            if mode in (1, 3):
                self.w(rn, base + imm, 64, sp=True)
        elif i == 0xD500401F:  # CFINV
            n, z, c, v = self.nzcv
            self.nzcv = (n, z, 1 - c, v)
        elif (i & 0x1F000000) == 0x10000000:  # ADR, ADRP
            imm = sx((((i >> 5) & 0x7FFFF) << 2) | ((i >> 29) & 3), 21)
            self.w(rd, ((pc & ~4095) + (imm << 12)) if sf else pc + imm)
        elif (i & 0x3F000000) == 0x18000000:  # LDR, LDRSW of a literal
            a = pc + 4 * sx((i >> 5) & 0x7FFFF, 19)
            opc = i >> 30
            v = m.load(a, 8 if opc == 1 else 4)
            if opc == 2:
                v = sx(v, 32) & M
            self.w(rd, v)
        elif (i & 0x1F800000) == 0x11000000:  # add/sub imm
            imm = (i >> 10) & 0xFFF
            if (i >> 22) & 1:
                imm <<= 12
            sub, s = (i >> 30) & 1, (i >> 29) & 1
            a = self.r(rn, True) & mask
            res, f = add_flags(a, (~imm & mask) if sub else imm, sub, size)
            if s:
                self.nzcv = f
            self.w(rd, res, size, sp=not s)
        elif (i & 0x1F800000) == 0x12000000:  # logical imm
            imm, _ = bit_masks((i >> 22) & 1, (i >> 10) & 63, (i >> 16) & 63, size)
            op = (i >> 29) & 3
            a = self.r(rn) & mask
            res = [a & imm, a | imm, a ^ imm, a & imm][op]
            if op == 3:
                self.nzcv = (res >> (size - 1), int(res == 0), 0, 0)
            self.w(rd, res, size, sp=op != 3)
        elif (i & 0x1F800000) == 0x12800000:  # movn/z/k
            op, hw, imm = (i >> 29) & 3, (i >> 21) & 3, (i >> 5) & 0xFFFF
            sh = 16 * hw
            if op == 0:
                v = ~(imm << sh)
            elif op == 2:
                v = imm << sh
            else:
                v = (self.r(rd) & ~(0xFFFF << sh)) | (imm << sh)
            self.w(rd, v, size)
        elif (i & 0x1F800000) == 0x13000000:  # bitfield
            opc, immr, imms = (i >> 29) & 3, (i >> 16) & 63, (i >> 10) & 63
            wmask, tmask = bit_masks((i >> 22) & 1, imms, immr, size)
            src = self.r(rn) & mask
            dst = (self.r(rd) & mask) if opc == 1 else 0
            bot = (dst & ~wmask) | (ror(src, immr, size) & wmask)
            top = (mask if (src >> imms) & 1 else 0) if opc == 0 else dst
            self.w(rd, (top & ~tmask) | (bot & tmask), size)
        elif (i & 0x1F800000) == 0x13800000:  # extr
            lsb = (i >> 10) & 63
            v = ((self.r(rn) & mask) << size) | (self.r(rm) & mask)
            self.w(rd, v >> lsb, size)
        elif (i & 0x1F000000) == 0x0A000000:  # logical reg
            kind, inv, amount = (i >> 22) & 3, (i >> 21) & 1, (i >> 10) & 63
            b = self.shifted(rm, kind, amount, size)
            if inv:
                b = ~b & mask
            op = (i >> 29) & 3
            a = self.r(rn) & mask
            res = [a & b, a | b, a ^ b, a & b][op]
            if op == 3:
                self.nzcv = (res >> (size - 1), int(res == 0), 0, 0)
            self.w(rd, res, size)
        elif (i & 0x1F200000) == 0x0B000000 or (i & 0x1F200000) == 0x0B200000:  # add/sub reg
            sub, s = (i >> 30) & 1, (i >> 29) & 1
            extended = (i >> 21) & 1
            if extended:
                option, amount = (i >> 13) & 7, (i >> 10) & 7
                v = self.r(rm)
                width = 8 << (option & 3)
                v &= (1 << width) - 1
                if option & 4:
                    v = sx(v, width)
                b = (v << amount) & mask
                a = self.r(rn, True) & mask
            else:
                b = self.shifted(rm, (i >> 22) & 3, (i >> 10) & 63, size)
                a = self.r(rn) & mask
            res, f = add_flags(a, (~b & mask) if sub else b, sub, size)
            if s:
                self.nzcv = f
            self.w(rd, res, size, sp=extended and not s)
        elif (i & 0x1FE00000) == 0x1A000000:  # adc/sbc
            sub, s = (i >> 30) & 1, (i >> 29) & 1
            b = self.r(rm) & mask
            res, f = add_flags(self.r(rn) & mask, (~b & mask) if sub else b, self.nzcv[2], size)
            if s:
                self.nzcv = f
            self.w(rd, res, size)
        elif (i & 0x1FE00000) == 0x1A800000:  # csel family
            op, o2 = (i >> 30) & 1, (i >> 10) & 1
            if self.cond((i >> 12) & 15):
                v = self.r(rn)
            else:
                v = self.r(rm)
                if op:
                    v = ~v
                if o2:
                    v = v + 1
            self.w(rd, v, size)
        elif (i & 0x1FE00000) == 0x1A400000:  # ccmp/ccmn
            sub = (i >> 30) & 1
            b = rm if (i >> 11) & 1 else self.r(rm) & mask
            if self.cond((i >> 12) & 15):
                _, self.nzcv = add_flags(self.r(rn) & mask, (~b & mask) if sub else b, sub, size)
            else:
                f = i & 15
                self.nzcv = (f >> 3 & 1, f >> 2 & 1, f >> 1 & 1, f & 1)
        elif (i & 0x1FE00000) == 0x1AC00000 and not (i >> 30) & 1:  # 2 source
            op = (i >> 10) & 63
            a, b = self.r(rn) & mask, self.r(rm) & mask
            if op == 2:
                v = a // b if b else 0
            elif op == 3:
                v = 0 if not b else int(abs(sx(a, size)) // abs(sx(b, size))) * (1 if (sx(a, size) < 0) == (sx(b, size) < 0) else -1)
            elif op == 8:
                v = a << (b % size)
            elif op == 9:
                v = a >> (b % size)
            elif op == 10:
                v = sx(a, size) >> (b % size)
            elif op == 11:
                v = ror(a, b, size)
            else:
                raise Exception('2src %08x at %x' % (i, pc))
            self.w(rd, v, size)
        elif (i & 0x1FE00000) == 0x1AC00000:  # 1 source
            op = (i >> 10) & 63
            a = self.r(rn) & mask
            if op == 4:
                v = size - a.bit_length()
            elif op == 0:
                v = int(format(a, '0%db' % size)[::-1], 2)
            elif op in (1, 2, 3):
                n = {1: 2, 2: 4, 3: 8}[op]
                bs = a.to_bytes(size // 8, 'little')
                v = int.from_bytes(b''.join(bs[k:k + n][::-1] for k in range(0, len(bs), n)), 'little')
            else:
                raise Exception('1src %08x at %x' % (i, pc))
            self.w(rd, v, size)
        elif (i & 0x1F000000) == 0x1B000000:  # 3 source
            op31, o0, ra = (i >> 21) & 7, (i >> 15) & 1, (i >> 10) & 31
            a, b, c = self.r(rn), self.r(rm), self.r(ra)
            if op31 == 0:
                p = (a & mask) * (b & mask)
            elif op31 == 1:
                p = sx(a & 0xFFFFFFFF, 32) * sx(b & 0xFFFFFFFF, 32)
            elif op31 == 5:
                p = (a & 0xFFFFFFFF) * (b & 0xFFFFFFFF)
            elif op31 == 2:
                self.w(rd, (sx(a, 64) * sx(b, 64)) >> 64)
                self.pc = nxt
                return
            elif op31 == 6:
                self.w(rd, (a * b) >> 64)
                self.pc = nxt
                return
            else:
                raise Exception('3src %08x at %x' % (i, pc))
            self.w(rd, c - p if o0 else c + p, size)
        elif (i & 0x7C000000) == 0x14000000:  # B, BL
            target = pc + 4 * sx(i & 0x3FFFFFF, 26)
            if i >> 31:
                self.x[30] = nxt
            nxt = target
        elif (i & 0xFF000010) == 0x54000000:
            if self.cond(i & 15):
                nxt = pc + 4 * sx((i >> 5) & 0x7FFFF, 19)
        elif (i & 0x7E000000) == 0x34000000:  # CBZ/CBNZ
            v = self.r(rd) & mask
            if (v != 0) == bool((i >> 24) & 1):
                nxt = pc + 4 * sx((i >> 5) & 0x7FFFF, 19)
        elif (i & 0x7E000000) == 0x36000000:  # TBZ/TBNZ
            bit = ((i >> 31) << 5) | ((i >> 19) & 31)
            if ((self.r(rd) >> bit) & 1) == ((i >> 24) & 1):
                nxt = pc + 4 * sx((i >> 5) & 0x3FFF, 14)
        elif (i & 0xFE1FFC1F) == 0xD61F0000:  # BR, BLR, RET
            target = self.r(rn)
            if (i >> 21) & 3 == 1:
                self.x[30] = nxt
            nxt = target
        elif (i & 0x3F000000) == 0x08000000:  # exclusives and ordered
            n = 1 << (i >> 30)
            a = self.r(rn, True)
            if (i & 0x3FA07C00) == 0x08A07C00:  # CAS
                old = m.load(a, n)
                if old == self.r(rm) & ((1 << (8 * n)) - 1):
                    m.store(a, self.r(rd), n)
                self.w(rm, old)
            elif (i & 0x3FFFFC00) == 0x089FFC00:  # STLR
                m.store(a, self.r(rd), n)
            elif (i & 0x3FFFFC00) == 0x08DFFC00:  # LDAR
                self.w(rd, m.load(a, n))
            else:
                raise Exception('excl %08x at %x' % (i, pc))
        elif (i & 0x3F200C00) == 0x38200000:  # LSE
            n = 1 << (i >> 30)
            a = self.r(rn, True)
            old = m.load(a, n)
            v = self.r(rm) & ((1 << (8 * n)) - 1)
            opc, o3 = (i >> 12) & 7, (i >> 15) & 1
            if o3 and opc == 0:
                new = v
            elif opc == 0:
                new = old + v
            elif opc == 1:
                new = old & ~v
            elif opc == 2:
                new = old ^ v
            elif opc == 3:
                new = old | v
            else:
                raise Exception('lse %08x at %x' % (i, pc))
            m.store(a, new, n)
            self.w(rd, old)
        elif (i & 0x3A000000) == 0x28000000:  # LDP/STP
            opc = i >> 30
            n = 8 if opc == 2 else 4
            mode = (i >> 23) & 7
            imm = sx((i >> 15) & 0x7F, 7) * n
            base = self.r(rn, True)
            a = base if mode == 1 else base + imm
            rt2 = (i >> 10) & 31
            if (i >> 22) & 1:
                v1, v2 = m.load(a, n), m.load(a + n, n)
                if opc == 1:
                    v1, v2 = sx(v1, 32), sx(v2, 32)
                self.w(rd, v1)
                self.w(rt2, v2)
            else:
                m.store(a, self.r(rd), n)
                m.store(a + n, self.r(rt2), n)
            if mode in (1, 3):
                self.w(rn, base + imm, 64, sp=True)
        elif (i & 0x3A000000) == 0x38000000:  # LDR/STR
            sz, opc = i >> 30, (i >> 22) & 3
            n = 1 << sz
            base = self.r(rn, True)
            write_back = None
            if (i >> 24) & 1:
                a = base + ((i >> 10) & 0xFFF) * n
            elif (i >> 21) & 1:
                option, s = (i >> 13) & 7, (i >> 12) & 1
                v = self.r(rm)
                if option & 3 == 2:
                    v &= 0xFFFFFFFF
                    if option & 4:
                        v = sx(v, 32)
                a = base + (v << (sz if s else 0))
            else:
                imm = sx((i >> 12) & 0x1FF, 9)
                mode = (i >> 10) & 3
                a = base if mode == 1 else base + imm
                if mode in (1, 3):
                    write_back = base + imm
            a &= M
            if opc == 0:
                m.store(a, self.r(rd), n)
            else:
                v = m.load(a, n)
                if opc >= 2:
                    v = sx(v, 8 * n) & (M if opc == 2 else 0xFFFFFFFF)
                self.w(rd, v)
            if write_back is not None:
                self.w(rn, write_back, 64, sp=True)
        else:
            raise Exception('unknown %08x at %x' % (i, pc))
        self.pc = nxt & M

    def shifted(self, rm, kind, amount, size):
        mask = (1 << size) - 1
        v = self.r(rm) & mask
        if kind == 0:
            return (v << amount) & mask
        if kind == 1:
            return v >> amount
        if kind == 2:
            return (sx(v, size) >> amount) & mask
        return ror(v, amount, size)

def run(path, trace, limit=2000000):
    m = Machine(path)
    stack_top = 0x7F0000000
    main = Thread(m, m.file.entry, stack_top - 4096)
    main.x[30] = 0xE000000000
    m.threads.append(main)
    out = open(trace, 'w')
    who, blocked, steps = 0, {}, 0
    while steps < limit:
        t = m.threads[who]
        if t.pc == 0xE000000000 or t.pc == 0xE000000010:
            t.done = True
            out.write('%d RETURNED\n' % who)
            if who == 0:
                break
            who = 0
            continue
        if t.pc in m.names:
            name, x = m.names[t.pc], t.x
            out.write('%d CALL %s %s lr %x sp %x\n' % (who, name, ' '.join('%x' % a for a in x[:6]), x[30], t.sp))
            result = 0
            nxt = x[30]
            if name in ('_mmap', '__kernelrpc_mach_vm_map_trap'):
                size = x[1] if name == '_mmap' else x[2]
                at = m.next_map
                m.next_map += (size + 0x3FFF & ~0x3FFF) + 0x4000
                if name == '_mmap':
                    result = at
                else:
                    m.store(x[1], at, 8)
            elif name == '_pthread_create':
                number = len(m.threads)
                m.store(x[0], 0x1000 + number, 8)
                child = Thread(m, x[2], 0x6F0000000 - number * 0x1000000, x[3])
                child.x[30] = 0xE000000010
                m.threads.append(child)
                out.write('%d SPAWN %d routine %x arg %x\n' % (who, number, x[2], x[3]))
            elif name == '___ulock_wait2':
                if who == 0 and len(m.threads) > 1 and not m.threads[1].done:
                    out.write('%d SWITCH\n' % who)
                    t.pc, t.x[0] = nxt, 0
                    who = 1
                    continue
            elif name in ('_exit', '__exit'):
                out.write('%d EXIT %d\n' % (who, x[0]))
                break
            elif name == '_pthread_exit':
                t.done = True
                who = 0
                continue
            elif name == '_getrlimit':
                m.store(x[1], 0x800000, 8)
                m.store(x[1] + 8, 0x800000, 8)
            elif name == '_sysconf':
                result = 16384
            elif name in ('___error',):
                result = 0x300000000
            elif name == '_pthread_self':
                result = 0x1000 + who
            elif name in ('_mprotect', '_signal', '_munmap', '___ulock_wake', '_pthread_detach', '_task_self_trap', '_OSAtomicAdd32', '_sched_yield'):
                pass
            else:
                raise Exception('call of ' + name)
            t.x[0] = result
            t.pc = nxt
            continue
        out.write('%d %x %08x %x\n' % (who, t.pc, m.load(t.pc, 4), t.sp))
        t.step()
        steps += 1
    out.write('END %d\n' % steps)

if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2])

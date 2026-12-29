# The parts of a Mach-O file that the tracer and the data generator need: segments, entry and the names that dyld binds.
import struct

class MachO:
    def __init__(self, path):
        data = open(path, 'rb').read()
        self.data = data
        assert struct.unpack_from('<I', data, 0)[0] == 0xfeedfacf
        ncmds = struct.unpack_from('<I', data, 16)[0]
        off = 32
        self.segments, self.entry, fixups = [], None, None
        for _ in range(ncmds):
            cmd, size = struct.unpack_from('<II', data, off)
            if cmd == 0x19:
                name = data[off + 8:off + 24].rstrip(b'\0').decode()
                vmaddr, vmsize, fileoff, filesize = struct.unpack_from('<QQQQ', data, off + 24)
                self.segments.append((name, vmaddr, vmsize, fileoff, filesize))
            elif cmd == 0x80000028:
                entryoff = struct.unpack_from('<Q', data, off + 8)[0]
                self.entry = self.address_of_offset(entryoff)
            elif cmd == 0x80000034:
                fixups = struct.unpack_from('<II', data, off + 8)
            off += size
        self.binds = self.read_binds(fixups)

    def address_of_offset(self, offset):
        for _, vmaddr, _, fileoff, filesize in self.segments:
            if fileoff <= offset < fileoff + filesize:
                return vmaddr + offset - fileoff
        raise ValueError(offset)

    def read_binds(self, fixups):
        data = self.data
        start = fixups[0]
        _, starts_off, imports_off, symbols_off, count, form, _ = struct.unpack_from('<7I', data, start)
        assert form == 1
        names = []
        for i in range(count):
            it = struct.unpack_from('<I', data, start + imports_off + 4 * i)[0]
            at = start + symbols_off + (it >> 9)
            names.append(data[at:data.index(b'\0', at)].decode())
        binds = {}
        base = self.segments[1][1]
        seg_count = struct.unpack_from('<I', data, start + starts_off)[0]
        for s in range(seg_count):
            info = struct.unpack_from('<I', data, start + starts_off + 4 + 4 * s)[0]
            if info == 0:
                continue
            at = start + starts_off + info
            _, page_size, pointer_format, segment_offset, _, page_count = struct.unpack_from('<IHHQIH', data, at)
            for p in range(page_count):
                first = struct.unpack_from('<H', data, at + 22 + 2 * p)[0]
                if first == 0xFFFF:
                    continue
                address = base + segment_offset + p * page_size + first
                while True:
                    offset = self.offset_of_address(address)
                    raw = struct.unpack_from('<Q', data, offset)[0]
                    if raw >> 63:
                        binds[address] = names[raw & 0xFFFFFF]
                    step = (raw >> 51) & 0xFFF
                    if step == 0:
                        break
                    address += step * 4
        return binds

    def offset_of_address(self, address):
        for _, vmaddr, _, fileoff, filesize in self.segments:
            if vmaddr <= address < vmaddr + filesize:
                return fileoff + address - vmaddr
        return None

    def word(self, address):
        return struct.unpack_from('<I', self.data, self.offset_of_address(address))[0]

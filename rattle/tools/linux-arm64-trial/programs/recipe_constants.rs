// Const generic arguments with the bits of instructions that the link changes. They are in a recipe, which is data.
#[derive(Clone, Copy)]
struct Marked<T: Copy, const N: u64>(T);

#[inline(never)]
fn number<T: Copy, const N: u64>(x: &Marked<T, N>) -> u64 {
    let _ = x;
    N
}

#[inline(never)]
fn outer<T: Copy>(x: T) -> u64 {
    number(&Marked::<T, 0xD500_401F>(x)) ^ (number(&Marked::<T, 0x38E0_8000>(x)) << 32)
}

fn main() -> u8 {
    println!("{:016x}", outer(std::hint::black_box(1u8)));
    0
}

fn main() {
    // Grows past a page, so that the heap maps, remaps and unmaps.
    let mut bytes = Vec::new();
    for i in 0..200_000u32 {
        bytes.push(i as u8);
    }
    let zeros = vec![0u8; 1 << 20];
    let text = String::from("heap");
    println!("{text} {} {}", bytes.len(), zeros.len());
}

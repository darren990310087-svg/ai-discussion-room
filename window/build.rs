fn main() {
    println!("cargo:rerun-if-changed=../app/icon.ico");
    winresource::WindowsResource::new()
        .set_icon_with_id("../app/icon.ico", "1")
        .set("ProductName", "AI協作討論室")
        .set("FileDescription", "AI協作討論室")
        .compile()
        .expect("放不進圖示");
}

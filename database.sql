PRAGMA foreign_keys = ON;

-- =====================================================================
-- 1. KHÁCH HÀNG & TÍCH ĐIỂM 
-- =====================================================================
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    email TEXT,
    address TEXT,
    points INTEGER DEFAULT 0,
    member_level TEXT DEFAULT 'Bronze'
);

-- =====================================================================
-- 2. DANH MỤC, SẢN PHẨM / MÓN ĂN & LỊCH SỬ GIÁ 
-- =====================================================================
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    barcode TEXT UNIQUE,
    qr_code TEXT UNIQUE,
    name TEXT NOT NULL,
    category_id INTEGER,
    price REAL NOT NULL CHECK(price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
    min_stock_level INTEGER NOT NULL DEFAULT 10 CHECK(min_stock_level >= 0),
    unit TEXT NOT NULL DEFAULT 'Phần',
    description TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    old_price REAL NOT NULL,
    new_price REAL NOT NULL,
    changed_at TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

-- =====================================================================
-- 3. NHẬT KÝ BIẾN ĐỘNG KHO (Phục vụ quản lý nhập/xuất/kiểm kê kho)
-- =====================================================================
CREATE TABLE IF NOT EXISTS inventory_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    change_type TEXT NOT NULL CHECK(change_type IN ('IMPORT', 'EXPORT', 'ADJUST')),
    quantity_change INTEGER NOT NULL,
    stock_before INTEGER NOT NULL DEFAULT 0,
    stock_after INTEGER NOT NULL DEFAULT 0,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

-- =====================================================================
-- 4. ĐƠN HÀNG & CHI TIẾT ĐƠN HÀNG 
-- =====================================================================
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT,
    subtotal REAL NOT NULL DEFAULT 0,
    discount_amount REAL NOT NULL DEFAULT 0,
    points_used INTEGER NOT NULL DEFAULT 0,
    points_earned INTEGER NOT NULL DEFAULT 0,
    total_amount REAL NOT NULL,
    amount_paid REAL NOT NULL,
    change_amount REAL NOT NULL DEFAULT 0,
    payment_method TEXT NOT NULL DEFAULT 'CASH',
    created_at TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS order_details (
    detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    subtotal REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT
);

-- =====================================================================
-- 5. DỮ LIỆU MẪU 
-- =====================================================================

-- 12 khách hàng tích điểm đủ hạng: Bronze (0-99), Silver (100-499), Gold (500-1499), Platinum (>=1500)
INSERT OR IGNORE INTO customers (id, name, phone, email, address, points, member_level) VALUES
('KH001', 'Nguyễn Văn A', '0975055777', 'nguyenvana@gmail.com', 'Quận 1, TP.HCM', 50, 'Bronze'),
('KH002', 'Nguyễn Văn B', '0975005878', 'nguyenvanb@gmail.com', 'Quận 3, TP.HCM', 95, 'Bronze'),
('KH003', 'Phạm Minh Anh', '0901112233', 'minhanh@example.com', 'Quận 5, TP.HCM', 150, 'Silver'),
('KH004', 'Hoàng Gia Bảo', '0904445566', 'giabao@example.com', 'TP. Thủ Đức, TP.HCM', 360, 'Gold'),
('KH005', 'Đặng Thanh Trúc', '0907778899', 'thanhtruc@example.com', 'Quận 7, TP.HCM', 820, 'Platinum'),
('KH006', 'Nguyễn Quốc Huy', '0912345601', 'quochuy@example.com', 'Quận 10, TP.HCM', 45, 'Bronze'),
('KH007', 'Trần Ngọc Hân', '0912345602', 'ngochan@example.com', 'Bình Thạnh, TP.HCM', 190, 'Silver'),
('KH008', 'Lê Tuấn Kiệt', '0912345603', 'tuankiet@example.com', 'Phú Nhuận, TP.HCM', 480, 'Gold'),
('KH009', 'Võ Thị Thu Thảo', '0912345604', 'thuthao@example.com', 'Tân Bình, TP.HCM', 950, 'Platinum'),
('KH010', 'Bùi Đức Mạnh', '0912345605', 'ducmanh@example.com', 'Quận 11, TP.HCM', 88, 'Bronze'),
('KH011', 'Đỗ Khánh Linh', '0912345606', 'khanhlinh@example.com', 'Quận 8, TP.HCM', 260, 'Silver'),
('KH012', 'Ngô Hải Đăng', '0912345607', 'haidang@example.com', 'Gò Vấp, TP.HCM', 1600, 'Platinum');

-- Danh mục món ăn & đồ uống
INSERT OR IGNORE INTO categories (name, description, is_active, created_at) VALUES
('Món ăn chính', 'Cơm, phở, bún, mì xào phục vụ tại quầy', 1, '2026-11-15 08:00:00'),
('Đồ ăn vặt', 'Gà rán, bánh mì, khoai tây chiên, viên chiên', 1, '2026-11-15 08:00:00'),
('Đồ uống', 'Trà đào, cà phê, trà sữa, nước ngọt đóng chai/lon', 1, '2026-11-15 08:00:00'),
('Tráng miệng', 'Bánh flan, bánh ngọt, món tráng miệng', 1, '2026-11-15 08:00:00');

-- Món ăn, đồ uống & sản phẩm (có mức tồn còn nhiều, sắp hết, hết hàng)
INSERT OR IGNORE INTO products (sku, barcode, qr_code, name, category_id, price, stock, min_stock_level, unit, description, is_active, updated_at) VALUES
('MON001', '8938501001011', 'QR_MON001', 'Cơm tấm sườn bì chả', 1, 45000.0, 35, 10, 'Phần', 'Cơm tấm kèm sườn nướng, bì, chả trứng, đồ chua', 1, '2026-11-15 08:00:00'),
('MON002', '8938501001028', 'QR_MON002', 'Phở bò tái nạm', 1, 50000.0, 8, 10, 'Tô', 'Phở bò nước dùng hầm xương, thịt tái nạm', 1, '2026-11-15 08:00:00'),
('MON003', '8938501001035', 'QR_MON003', 'Bún chả Hà Nội', 1, 45000.0, 18, 8, 'Phần', 'Bún tươi kèm chả viên và chả miếng nướng than', 1, '2026-11-15 08:00:00'),
('MON004', '8938501001042', 'QR_MON004', 'Mì Ý sốt bò bằm', 1, 48000.0, 0, 6, 'Phần', 'Mì spaghetti sốt cà chua bò bằm phô mai', 1, '2026-11-15 08:00:00'),
('SNK001', '8938501001059', 'QR_SNK001', 'Bánh mì thịt nguội đặc biệt', 2, 25000.0, 28, 8, 'Ổ', 'Bánh mì giòn kẹp chả lụa, jambon, pate, rau dưa', 1, '2026-11-15 08:00:00'),
('SNK002', '8938501001066', 'QR_SNK002', 'Gà rán giòn cay (2 miếng)', 2, 55000.0, 6, 8, 'Phần', '2 miếng đùi/cánh gà tẩm bột chiên giòn cay', 1, '2026-11-15 08:00:00'),
('SNK003', '8938501001073', 'QR_SNK003', 'Khoai tây chiên lắc phô mai', 2, 28000.0, 22, 7, 'Phần', 'Khoai tây chiên vàng giòn lắc bột phô mai', 1, '2026-11-15 08:00:00'),
('DRK001', '8934588012228', 'QR_DRK001', 'Coca-Cola lon 330ml', 3, 12000.0, 50, 12, 'Lon', 'Nước giải khát có ga lon 330ml', 1, '2026-11-15 08:00:00'),
('DRK002', '8938501001080', 'QR_DRK002', 'Trà đào cam sả', 3, 25000.0, 4, 8, 'Ly', 'Trà đào miếng đào giòn, cam vàng và sả tươi', 1, '2026-11-15 08:00:00'),
('DST001', '8938501001097', 'QR_DST001', 'Bánh flan caramel', 4, 15000.0, 16, 6, 'Cái', 'Bánh flan trứng sữa mềm mịn sốt caramel', 1, '2026-11-15 08:00:00');

-- Lịch sử giá mẫu
INSERT OR IGNORE INTO price_history (product_id, old_price, new_price, changed_at) VALUES
(1, 42000.0, 45000.0, '2026-11-10 09:00:00'),
(8, 10000.0, 12000.0, '2026-11-12 10:30:00');

-- Đơn hàng & chi tiết đơn hàng mẫu
INSERT OR IGNORE INTO orders (
    order_id, customer_id, subtotal, discount_amount,
    points_used, points_earned, total_amount, amount_paid,
    change_amount, payment_method, created_at
) VALUES
('HD20261115120001', 'KH003', 82000.0, 0.0, 0, 8, 82000.0, 100000.0, 18000.0, 'CASH', '2026-11-15 12:00:01');

INSERT OR IGNORE INTO order_details (
    order_id, product_id, product_name, quantity, unit_price, subtotal
) VALUES
('HD20261115120001', 1, 'Cơm tấm sườn bì chả', 1, 45000.0, 45000.0),
('HD20261115120001', 5, 'Bánh mì thịt nguội đặc biệt', 1, 25000.0, 25000.0),
('HD20261115120001', 8, 'Coca-Cola lon 330ml', 1, 12000.0, 12000.0);

-- Nhật ký kho mẫu
INSERT OR IGNORE INTO inventory_logs (product_id, change_type, quantity_change, stock_before, stock_after, note, created_at) VALUES
(1, 'IMPORT', 36, 0, 36, 'Nhập Cơm tấm sườn bì chả đầu ca', '2026-11-15 07:30:00'),
(1, 'EXPORT', -1, 36, 35, 'Xuất bán theo đơn HD20261115120001', '2026-11-15 12:00:01'),
(2, 'IMPORT', 8, 0, 8, 'Nhập Phở bò tái nạm đầu ca (sắp hết)', '2026-11-15 07:30:00'),
(5, 'IMPORT', 29, 0, 29, 'Nhập Bánh mì thịt nguội đặc biệt đầu ca', '2026-11-15 07:30:00'),
(5, 'EXPORT', -1, 29, 28, 'Xuất bán theo đơn HD20261115120001', '2026-11-15 12:00:01'),
(8, 'IMPORT', 51, 0, 51, 'Nhập Coca-Cola lon 330ml đầu ca', '2026-11-15 07:30:00'),
(8, 'EXPORT', -1, 51, 50, 'Xuất bán theo đơn HD20261115120001', '2026-11-15 12:00:01');
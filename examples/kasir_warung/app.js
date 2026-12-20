const KEY_PRODUCTS = "niat_warung_products_v1";
const KEY_TX = "niat_warung_tx_v1";

const DEFAULT_PRODUCTS = [
  { barcode: "8998866200109", name: "Indomie Goreng", price: 3500 },
  { barcode: "8992753101105", name: "Aqua 600ml", price: 4000 },
  { barcode: "8991002101012", name: "Kopi Kapal Api Sachet", price: 2000 },
  { barcode: "8999999000001", name: "Telur 1/4 kg", price: 7500 },
  { barcode: "8999999000002", name: "Beras 1 Liter", price: 14000 },
  { barcode: "8999999000003", name: "Gas LPG 3 kg", price: 22000 }
];

let products = JSON.parse(localStorage.getItem(KEY_PRODUCTS) || "null") || DEFAULT_PRODUCTS;
let transactions = JSON.parse(localStorage.getItem(KEY_TX) || "[]");
let cart = {};
let stream = null;
let scanTimer = null;

const rp = (n) => "Rp " + Number(n || 0).toLocaleString("id-ID");
const saveProducts = () => localStorage.setItem(KEY_PRODUCTS, JSON.stringify(products));
const saveTx = () => localStorage.setItem(KEY_TX, JSON.stringify(transactions));

// Tab navigation
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "laporan") renderReport();
  });
});

function renderProducts() {
  const q = document.getElementById("quickProducts");
  const pl = document.getElementById("productList");
  q.innerHTML = products.slice(0, 6).map((p) =>
    `<button class="qbtn" type="button" data-code="${p.barcode}">${p.name}<span>${rp(p.price)}</span></button>`
  ).join("");
  q.querySelectorAll(".qbtn").forEach((b) => b.addEventListener("click", () => addByBarcode(b.dataset.code)));

  pl.innerHTML = products.map((p, idx) =>
    `<div class="item">
      <div><strong>${p.name}</strong><div class="meta">${p.barcode} • ${rp(p.price)}</div></div>
      <button class="sec small" type="button" data-del="${idx}">Hapus</button>
    </div>`
  ).join("");
  pl.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => {
    products.splice(Number(b.dataset.del), 1);
    saveProducts();
    renderProducts();
  }));
}

function addByBarcode(code) {
  const clean = (code || "").trim();
  if (!clean) return;
  const prod = products.find((p) => p.barcode === clean);
  if (!prod) {
    document.getElementById("scanMsg").textContent = "Barcode " + clean + " belum ada. Tambahkan di tab Produk.";
    document.getElementById("pBarcode").value = clean;
    return;
  }
  if (!cart[clean]) cart[clean] = { ...prod, qty: 0 };
  cart[clean].qty += 1;
  document.getElementById("scanMsg").textContent = "Masuk keranjang: " + prod.name;
  renderCart();
}

function getCartTotal() {
  return Object.values(cart).reduce((s, it) => s + it.price * it.qty, 0);
}

function updateChange() {
  const total = getCartTotal();
  const pay = Number(document.getElementById("payInput").value || 0);
  const diff = pay - total;
  const out = document.getElementById("changeOut");
  out.textContent = diff >= 0 ? rp(diff) : "Kurang " + rp(Math.abs(diff));
}

function renderCart() {
  const el = document.getElementById("cartList");
  const items = Object.values(cart);
  if (!items.length) {
    el.innerHTML = '<p class="empty">Keranjang masih kosong.</p>';
  } else {
    el.innerHTML = items.map((it) =>
      `<div class="item">
        <div><strong>${it.name}</strong><div class="meta">${rp(it.price)} × ${it.qty} = ${rp(it.price * it.qty)}</div></div>
        <div class="qty">
          <button class="sec small" type="button" data-dec="${it.barcode}">-</button>
          <button class="small" type="button" data-inc="${it.barcode}">+</button>
        </div>
      </div>`
    ).join("");
    el.querySelectorAll("[data-dec]").forEach((b) => b.addEventListener("click", () => {
      const k = b.dataset.dec;
      cart[k].qty -= 1;
      if (cart[k].qty <= 0) delete cart[k];
      renderCart();
    }));
    el.querySelectorAll("[data-inc]").forEach((b) => b.addEventListener("click", () => {
      cart[b.dataset.inc].qty += 1;
      renderCart();
    }));
  }
  document.getElementById("cartTotal").textContent = rp(getCartTotal());
  updateChange();
}

function renderReport() {
  const omzet = transactions.reduce((s, t) => s + t.total, 0);
  document.getElementById("kpiOmzet").textContent = rp(omzet);
  document.getElementById("kpiCount").textContent = String(transactions.length);
  const list = document.getElementById("txList");
  if (!transactions.length) {
    list.innerHTML = '<p class="empty">Belum ada transaksi tercatat.</p>';
    return;
  }
  list.innerHTML = transactions.slice().reverse().map((t) =>
    `<div class="item">
      <div><strong>${rp(t.total)}</strong><div class="meta">${t.time} • ${t.summary}</div></div>
      <span class="meta">Bayar ${rp(t.pay)}</span>
    </div>`
  ).join("");
}

// Barcode input & checkout handlers
document.getElementById("btnAddBarcode").addEventListener("click", () => {
  const inp = document.getElementById("barcodeInput");
  addByBarcode(inp.value);
  inp.value = "";
});
document.getElementById("barcodeInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    addByBarcode(e.target.value);
    e.target.value = "";
  }
});
document.getElementById("payInput").addEventListener("input", updateChange);
document.getElementById("btnExact").addEventListener("click", () => {
  document.getElementById("payInput").value = String(getCartTotal());
  updateChange();
});
document.getElementById("btnClearCart").addEventListener("click", () => {
  cart = {};
  document.getElementById("payInput").value = "";
  renderCart();
});
document.getElementById("btnCheckout").addEventListener("click", () => {
  const items = Object.values(cart);
  if (!items.length) return alert("Keranjang masih kosong.");
  const total = getCartTotal();
  const pay = Number(document.getElementById("payInput").value || total);
  if (pay < total) return alert("Uang bayar kurang.");
  transactions.push({
    time: new Date().toLocaleString("id-ID"),
    total,
    pay,
    change: pay - total,
    summary: items.map((i) => `${i.name} x${i.qty}`).join(", ")
  });
  saveTx();
  cart = {};
  document.getElementById("payInput").value = "";
  renderCart();
  document.getElementById("scanMsg").textContent = "Transaksi tersimpan! Kembalian: " + rp(pay - total);
});

// Product form
document.getElementById("btnSaveProduct").addEventListener("click", () => {
  const barcode = document.getElementById("pBarcode").value.trim();
  const name = document.getElementById("pName").value.trim();
  const price = Number(document.getElementById("pPrice").value || 0);
  if (!barcode || !name || price <= 0) return alert("Lengkapi barcode, nama, dan harga.");
  const idx = products.findIndex((p) => p.barcode === barcode);
  if (idx >= 0) products[idx] = { barcode, name, price };
  else products.push({ barcode, name, price });
  saveProducts();
  renderProducts();
  document.getElementById("pBarcode").value = "";
  document.getElementById("pName").value = "";
  document.getElementById("pPrice").value = "";
});

// Export CSV & reset
document.getElementById("btnExportCsv").addEventListener("click", () => {
  if (!transactions.length) return alert("Belum ada transaksi untuk diexport.");
  const rows = ["Waktu,Total,Bayar,Kembalian,Detail"];
  transactions.forEach((t) => {
    rows.push(`"${t.time}",${t.total},${t.pay},${t.change},"${t.summary.replace(/"/g, '""')}"`);
  });
  const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "laporan_kasir_warung.csv";
  a.click();
});
document.getElementById("btnResetLog").addEventListener("click", () => {
  if (!confirm("Hapus semua riwayat transaksi?")) return;
  transactions = [];
  saveTx();
  renderReport();
});

// Camera barcode scanner (BarcodeDetector API)
const btnScan = document.getElementById("btnScan");
const btnStopScan = document.getElementById("btnStopScan");
const videoWrap = document.getElementById("videoWrap");
const video = document.getElementById("video");
const scanMsg = document.getElementById("scanMsg");

function stopCamera() {
  if (scanTimer) { clearInterval(scanTimer); scanTimer = null; }
  if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; }
  videoWrap.style.display = "none";
  btnScan.style.display = "inline-block";
  btnStopScan.style.display = "none";
}

btnStopScan.addEventListener("click", stopCamera);
btnScan.addEventListener("click", async () => {
  if (!("BarcodeDetector" in window)) {
    scanMsg.textContent = "Browser ini belum mendukung BarcodeDetector otomatis. Gunakan input manual atau tombol cepat.";
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    video.srcObject = stream;
    await video.play();
    videoWrap.style.display = "block";
    btnScan.style.display = "none";
    btnStopScan.style.display = "inline-block";
    scanMsg.textContent = "Arahkan kamera ke barcode barang...";
    const detector = new BarcodeDetector({ formats: ["ean_13", "ean_8", "code_128", "qr_code"] });
    let lastCode = "";
    let lastAt = 0;
    scanTimer = setInterval(async () => {
      try {
        const codes = await detector.detect(video);
        if (codes.length > 0) {
          const val = codes[0].rawValue;
          const now = Date.now();
          if (val !== lastCode || now - lastAt > 1800) {
            lastCode = val;
            lastAt = now;
            addByBarcode(val);
            if (navigator.vibrate) navigator.vibrate(80);
          }
        }
      } catch {}
    }, 350);
  } catch (err) {
    scanMsg.textContent = "Gagal buka kamera: " + err.message;
  }
});

renderProducts();
renderCart();
renderReport();

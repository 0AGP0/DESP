# 55 etkinlik — animasyon ailesi

Kaynak kimlikler: `data/catalog_v1.json`. Çizimler: `docs/anim-preview/*.ase`.
Onaylanan gövde tipi korunur. Telefon, kitap, yemek ve fincan gövdeye gömülmez; ayrı cisim olarak biner.

Dizi izleme, oturma turunda ayrı gövde tipi bozulduğu için onaylanan kanepede oturuşu kullanır.
Göz molası, masa oturuş tipi bozulduğu için onaylanan masa oturuşunu kullanır.
Yatak kenarı müzik ve nefes, onaylanan ön oturuşu yatak kenarında kullanır.

| # | Kimlik | Etkinlik | Aile | Çizim | Cisim |
|---|---|---|---|---|---|
| 1 | uyu | Uyku | Uzanma | uyu.ase | yok |
| 2 | kestir | Kestirme | Uzanma | uyu.ase | yok |
| 3 | dinlen | Dinlenme | Kanepe dinlenme | dinlen.ase | yok |
| 4 | dizi | Dizi izleme | Kanepe dinlenme | dinlen.ase | yok |
| 5 | muzik | Müzik | Kanepe dinlenme | dinlen.ase | yok |
| 6 | tel_chat | Telefonda yazışma | Telefon | telefon.ase | telefon |
| 7 | scroll | Telefonda kaydırma | Telefon | telefon.ase | telefon |
| 8 | kitap | Kitap okuma | Kitap | kitap.ase | kitap |
| 9 | yatakta_oku | Yatakta okuma | Kitap | kitap.ase | kitap |
| 10 | yatakta_tel | Yatakta telefon | Telefon | telefon.ase | telefon |
| 11 | yatakta_muzik | Yatakta müzik | Yatak kenarı oturuş | dinlen.ase | yok |
| 12 | giyin | Giyinme | Giyinme | giyin.ase | yok |
| 13 | pc_surf | Bilgisayarda gezinme | Masada yazma | goz.ase | yok |
| 14 | mail | Posta | Masada yazma | goz.ase | yok |
| 15 | ders | Ders | Masada kitap | goz.ase | kitap |
| 16 | ye_masa | Masada yemek | Masada yemek | ye-masa.ase | yemek |
| 17 | atistir | Atıştırma | Kanepe atıştırma | atistir.ase | yemek |
| 18 | yika | El yıkama | El yıkama | yika.ase | yok |
| 19 | dus | Duş | Duş | karakter yok | su |
| 20 | tuvalet | Tuvalet | Tuvalet | tuvalet.ase | yok |
| 21 | pencere | Pencereden bakma | Pencere bakışı | look.ase | yok |
| 22 | cam | Camdan bakma | Pencere bakışı | look.ase | yok |
| 23 | egzersiz | Egzersiz | Egzersiz | exercise.ase | yok |
| 24 | sehpa | Sehpa | Kısa ayakta kullanma | lamba.ase | yok |
| 25 | kahve | Kahve | Kahve | kahve.ase | fincan |
| 26 | dolap | Dolap | Dolap | dolap.ase | yok |
| 27 | komodin | Komodin | Kısa ayakta kullanma | lamba.ase | yok |
| 28 | lamba | Lamba | Kısa ayakta kullanma | lamba.ase | yok |
| 29 | salona | Salona geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 30 | banyoya | Banyoya geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 31 | yataga | Yatağa geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 32 | hol_s | Hole geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 33 | hol_y | Hole geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 34 | hol_b | Hole geçiş | Oda geçişi | walk.ase + kapi.ase | yok |
| 35 | teslimat | Teslimat | Teslimat | teslimat.ase | paket |
| 36 | cizim | Çizim | Masada çizim | cizim.ase | yok |
| 37 | hikaye_yaz | Hikâye yazma | Masada yazma | goz.ase | yok |
| 38 | turnuva | Turnuva | Telefon | telefon.ase | telefon |
| 39 | bilmece | Bilmece | Telefon | telefon.ase | telefon |
| 40 | urun_incele | Ürün bakma | Masada yazma | goz.ase | yok |
| 41 | masa_topla | Masa toplama | Silme / toplama | silme.ase | yok |
| 42 | goz_molasi | Göz molası | Masada yazma | goz.ase | yok |
| 43 | sehpa_sil | Sehpa silme | Silme / toplama | silme.ase | yok |
| 44 | yatak_topla | Yatak toplama | Silme / toplama | silme.ase | yok |
| 45 | gardrop_ayikla | Dolap ayıklama | Dolap | dolap.ase | yok |
| 46 | sudoku | Sudoku | Telefon | telefon.ase | telefon |
| 47 | gunluk | Günlük | Telefon | telefon.ase | telefon |
| 48 | foto_arsiv | Fotoğraf arşivi | Telefon | telefon.ase | telefon |
| 49 | ortak_oyku | Ortak öykü | Telefon | telefon.ase | telefon |
| 50 | nefes | Nefes | Yatak kenarı oturuş | dinlen.ase | yok |
| 51 | dis_fircala | Diş fırçalama | Diş fırçalama | dis.ase | yok |
| 52 | cilt_bakim | Cilt bakımı | Yüz bakımı | cilt.ase | yok |
| 53 | tirnak_kes | Tırnak kesme | Tırnak | tirnak.ase | yok |
| 54 | lavabo_temizle | Lavabo silme | Lavabo silme | lavabo-sil.ase | yok |
| 55 | disari | Dışarı çıkma | Dışarı | disari.ase | yok |

Serbest dolaşma bu 55 kimliğin dışındadır: ayakta bekleme `idle.ase`, yürüyüş `walk.ase`.

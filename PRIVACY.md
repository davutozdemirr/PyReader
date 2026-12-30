# PyReader privacy policy

[English README](README.md) · [Türkçe gizlilik metni](#gizlilik-ve-yerel-veriler)

PyReader reads process information on your Windows computer to show resource use and manage the scripts you choose. It has no user account, analytics service or automatic upload. PyReader does not send process data, settings, logs or exported files to the developer or advertisers. Scripts you run can connect to external services independently. Microsoft Store and GitHub handle downloads under their own privacy policies.

## Data on your device

- PyReader can read process names, identifiers, paths, command lines, CPU and memory measurements, child processes, network endpoints and recent events. It keeps up to 300 lines of console output per managed bot in memory. Close the app to release this data.
- Language, display preferences and up to eight recent script locations are saved locally. Bot profiles include names, groups, paths, limits, schedules and monitoring preferences. Resource history stores per-minute CPU and RAM readings under a local profile identifier or an aggregate series. Older records are pruned as new readings arrive.
- You control copying and exports. Full commands may contain secrets. Exports omit full paths and command lines but include script names and process IDs. Redaction cannot catch every secret. Review files before sharing and delete them separately. Windows clipboard history may retain copied text.

## Your controls

Clear the console, delete a history series, or remove a profile in Bot center. Removing a profile leaves the script in place. For a full reset, close PyReader, back up anything you need and remove its local settings. The standalone app uses `%LOCALAPPDATA%\PyReader` or the fallback `.pyreader` directory in the user profile. Windows may redirect packaged app data to the package folder. For the Store version use the reset option under Windows app settings where available.

For privacy questions, use [project support](https://github.com/davutozdemirr/PyReader/issues). Issues are public. Never post private logs, paths or credentials. Follow the [security reporting instructions](SECURITY.md) for sensitive concerns.


# Gizlilik ve yerel veriler

[PyReader’a dön](README.tr.md)

PyReader çalışma sırasında süreçleri yerel Windows oturumundan okur. Uygulamada hesap, analiz servisi, uzaktan günlük gönderimi veya otomatik yükleme bulunmaz. Kurulum sırasında paket yöneticisi bağımlılıkları indirir. Başlattığınız betikler kendi kodlarının izin verdiği ağ işlemlerini yapabilir.

## Hangi bilgi nerede kalır?

Windows'ta varsayılan veri klasörü `%LOCALAPPDATA%\PyReader` dizinidir. Bu değişken yoksa kullanıcı klasöründe `.pyreader` kullanılır. Bu dosyalar düz metin veya yerel veritabanı biçimindedir.

| Yer | İçerik | Ne zaman kaldırılır? |
| --- | --- | --- |
| `settings.json` | Pencere, sıralama ve görünüm tercihleri ile en son sekiz betiğin yolları, yorumlayıcıları ve çalışma klasörleri | Uygulama kapalıyken dosyayı kaldırabilirsiniz. |
| `profiles.json` | Profil adları, gruplar, yerel yollar, eşikler ve zamanlama | Bot merkezinden **Profili sil** seçeneğini kullanın. Bu işlem betik dosyasını korur. |
| `metrics.sqlite3` | Dakika, sayısal CPU ve RAM örneği, rastgele profil kimliği veya toplu seri | Son 24 saat görüntülenir. Eski satırlar yeni ölçümler geldikçe düzenli olarak temizlenir. **Geçmişi sil** seçili serinin satırlarını kaldırır. |
| Uygulama belleği | Süreç komutu, ağ uçları, olaylar ve profil başına en fazla 300 konsol satırı | Konsolu temizleyebilir veya uygulamayı kapatabilirsiniz. |
| Seçtiğiniz CSV veya JSON | Betik adı, PID, üst PID, tür, durum, kaynaklar, alt süreç sayısı ve süre | Dosyayı siz yönetirsiniz. |

Eski sürümden kalan son kullanılanlar kayıtlarında argüman varsa bu sürüm onları yüklemez. Ayarlar bir sonraki kez başarıyla kaydedildiğinde argüman alanı çıkarılır. Eski dışa aktarımlar ve yedekler kendiliğinden değişmez.

[Performans testi](tools/benchmark.py) geçici ayar klasörü kullanır. CPU, RAM ve kare zamanlarını toplu olarak terminale yazar. Gerçek bot profillerini veya zamanlamalarını yüklemez.

## Paylaşmadan önce

- **Tüm komutu kopyalama** işlemi onay ister. Komut satırında parola, erişim anahtarı veya kişisel bir yol bulunabilir. Panoya kopyaladıktan sonra veriyi PyReader yönetmez.
- Konsol bazı anahtarları, adresleri ve uzun değerleri maskeler. Serbest metin her türlü özel veriyi içerebilir. Gerçek konsol çıktısını veya uygulama ekranını olduğu gibi paylaşmayın.
- CSV ve JSON, tam yolları ve komutları dışarıda tutar. Betik adı projenizi tanıtabilir. Dosyayı paylaşmadan önce kontrol edin.
- Kendi görsellerinizi üretirken örnek dosyalar ve kurgu veriler kullanın. Ana liste, grup adları, çalışma klasörleri, ağ görünümü ve saatler de bilgi verebilir.
- Profil ve ayar dosyalarını depo dışında tutun. Başka birinden aldığınız profili veya yorumlayıcıyı incelemeden kullanmayın.

## Yerel verileri sıfırlama

Önce botların durumunu kontrol edip PyReader'dan çıkın. Ayarlar, profiller ve geçmişin tamamını kaldırmak istiyorsanız yalnızca yukarıdaki uygulama veri klasörünü inceleyin ve saklamak istediğiniz kayıtları ayırın. Veritabanından satır silmek, disk üzerindeki eski kopyaların güvenli biçimde yok edildiği anlamına gelmez.

Dosya denetiminin kapsamı ve ilk paylaşım adımları [katkı rehberinde](CONTRIBUTING.md) açıklanır.

Windows, Store sürümünün verilerini paket klasörüne yönlendirebilir. Sıfırlamak için Windows uygulama ayarlarındaki sıfırlama seçeneğini kullanabilirsiniz. [Destek](https://github.com/davutozdemirr/PyReader/issues) sayfası herkese açıktır. Özel bilgi paylaşmayın.

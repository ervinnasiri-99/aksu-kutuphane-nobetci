# Aksu Kütüphane • Windows öğrenci istemcisi

Bu kılavuz, kullanıcı hesabıyla çalışan **Öğrenci 1.2** sürümünü anlatır. Başlatıcısı `launch_student.py`, paketi `student/`, derleme komutu `build-student.cmd` dosyasıdır. Mevcut `agent` başlatıcısı ve `build.cmd` ayrı bir sürüme aittir. İki istemciyi aynı PC kimliğiyle aynı anda çalıştırmayın.

Öğrenci okul numarası ve 10, 40 veya 80 dakikalık süreyle oturum ister. Onaydan sonra sağ üstteki panel kalan süreyi gösterir. Paneli PC adından sürükleyebilir, küçültebilir, süre uzatma veya USB yazma izni isteyebilirsiniz. Nöbetçi duyuruları ayrı pencerede görünür.

## Altı bilgisayarı teslim alma

[Altı masa kontrol listesini](Alti-Masa-Kontrol.html) indirip aynı bilgisayarda tarayıcıyla açın. İnternet gerektirmez. Beş ortak kontrol, her masa için 12 kontrol ve dört toplu deneme olmak üzere 81 kutu vardır. İşaretler tarayıcıda yerel olarak tutulur ve cihazlar arasında eşitlenmez. Sonuçları **Yazdır / PDF** ile saklayın. Parola, anahtar veya öğrenci bilgilerini notlara yazmayın.

1. Kurulumun ardından her makinenin kendi diskinden açıldığını ve öğrenci hesabının standart kullanıcı olduğunu doğrulayın. Ortak yönetici parolalarını ve varsayılan sunucu anahtarlarını gerçek kullanım öncesinde değiştirin.
2. Her bilgisayarda `C:\ProgramData\AksuKutuphane\install.log` dosyasını inceleyin. Günlük yoksa ilk açılış betiğinin çalıştığını varsaymayın. Word ve Excel'i açıp deneme belgesi kaydedin. Kurulum betiği öğrenci uygulamasını kendisi kurmuyor.
3. Önce PC-01 üzerinde aşağıdaki bağlantıyı gerçek sunucuyla ve örnek öğrenci verileriyle deneyin. Ardından PC-02 ile PC-06 arasındaki masaları kendi kimlikleriyle bağlayın. Panelde PC-07 ve PC-08 kullanılmıyorsa çevrimdışı görünebilir.
4. Altı masa birlikte çalışırken tek masayı duraklatın. Diğer beş oturum devam etmeli. Aynı masada öğrenci değiştirip önceki öğrencinin süre veya USB talebinin reddedildiğini kontrol edin. Paneldeki USB onayı tek başına Windows yazma politikasını doğrulamaz.

## Hızlı deneme

Windows paketini açtıysanız `AksuOgrenci.exe` dosyasına çift tıklayıp **Demo aç** seçeneğini kullanın. Sunucuya bağlanmak için PC kimliğini seçin, **Sunucu ara** ile bulunan adresleri inceleyin veya adresi elle girin. Nöbetçiyle adresi doğruladıktan sonra bağlantı anahtarını girip **Bağlan** seçeneğine basın. Uygulama anahtarı diske kaydetmez. Şifresiz ağ seçeneği yalnızca izole testler içindir.

Windows 11 ve Tk içeren Python 3.11+ ile `client-agent` klasöründe PowerShell kullanın.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r student/requirements.txt
.\.venv\Scripts\python.exe -m student --demo
```

Demoda örnek olarak `1234` girin. Talepler bilgisayarda otomatik onaylanır. Ağ bağlantısı kurulmaz. **Demoyu bitir** ile başlangıca dönün. **Esc** uygulamadan çıkar.

## Sunucuya bağlanma

İstemci 1.2, sunucunun `94240cf` güncellemesini gerektirir. Bağlantı anahtarı WebSocket açılışında `Authorization: Bearer` başlığında iletilir. Erişim reddedilirse otomatik denemeler durur. Başlangıç ekranında **Vazgeç** ile bağlantı denemesini iptal edebilirsiniz. Bağlantı kesilirse **Bağlantı ayarları** ile adresi ve anahtarı uygulamayı kapatmadan değiştirin. Kaynak koddan bu ekranı açmak için `python -m student --setup` kullanın.

### Ortam değişkenleriyle başlatma

1. Her bilgisayara `PC-01` ile `PC-08` arasında ayrı bir kimlik verin.
2. İsterseniz sunucu adaylarını listeleyin. UDP keşfi yanıt veren makinenin kimliğini doğrulamaz. Nöbetçiyle adresi doğruladıktan sonra bağlantı adresini ayarlayın.
3. Sunucuyla aynı `AKSU_AGENT_SECRET` değerini çalışma ortamına verin. Aşağıdaki komut anahtarı gizli girmenizi sağlar. Anahtarı kaynak koduna veya komut satırı argümanlarına eklemeyin.

```powershell
.\.venv\Scripts\python.exe -m student --pc PC-01 --discover
$env:AKSU_PC_ID = 'PC-01'
$env:AKSU_SERVER = 'ws://127.0.0.1:8080'
$env:AKSU_AGENT_SECRET = [System.Net.NetworkCredential]::new('', (Read-Host 'Sunucu anahtarı' -AsSecureString)).Password
.\.venv\Scripts\python.exe -m student
```

Örnekte sunucu aynı bilgisayarda çalışır. Başka makinelerde TLS destekli bir `wss://` adresi kullanın. Şifresiz `ws://` için yerel makine dışında `--allow-insecure` gerekir. Bu seçenek anahtarı ve öğrenci verilerini ağda açık iletir. Yalnızca izole test ağında yapay verilerle kullanın.

İstemci her 5 saniyede oturum ekranının durumunu ve CPU / RAM kullanımını gönderir. Bağlantı kesilince öğrenci bilgileri ekrandan kalkar. İstemci 1–30 saniye aralıklarla yeniden bağlanır ve sunucudan güncel durumu alır. Eski talepler otomatik tekrarlanmaz.

### Talep ve süre göstergeleri

Süre çubuğu istemcinin o bağlantıda gördüğü ilk süreye ve ek sürelere göre kalan payı gösterir. Önceki bağlantıda geçen süre hesaba katılmaz. Duraklatma çubuğu dondurur. Sınırsız oturumda çubuk gizlenir.

**Duyurular** düğmesiyle son 10 duyuruya ulaşabilirsiniz. Bu liste oturum değiştiğinde, kapandığında veya bağlantı kesildiğinde temizlenir. Açık talep formunun metni panel küçültüldüğünde ve aynı etkin oturum yenilendiğinde korunur. Duraklatma veya oturum değişikliği taslağı siler.

Her talebin ayrı bir kimliği vardır. Aynı türdeki talebi yeniden göndermek için 30 saniye beklenir. Ret gelirse gerekçe gösterilir ve öğrenci hemen tekrar talep oluşturabilir. Panel küçültülmüşse sonuç geldiğinde açılır. Oturum sayacı son 5 dakikada sarıya, son 1 dakikada kırmızıya döner. Süreli USB onayı ayrı bir sayaçla gösterilir. Saat dilimi içermeyen sunucu tarihleri için bilgisayarlarda aynı yerel saati kullanın.

Uzatma ve USB talepleri etkin oturum kimliğiyle gönderilir. Oturum değişirse istemci kuyrukta kalan eski talepleri göndermez. Sunucu `95b2389` sürümünden itibaren, onay sırasında talepteki `session_id` etkin oturumla eşleşmezse talebi reddeder ve HTTP 409 döndürür.

## Kapsam

Bu sürüm kullanıcı oturumunda çalışır. Tam ekran arayüzden çıkılabilir. Windows oturumunu kilitlemez. USB izni sunucu onayını gösterir, Windows yazma politikasını değiştirmez. Windows servisi, müdahale alarmı, ekran aktarımı, işlem ve dosya yönetimi veya uzaktan kapatma içermez. Dağıtım öncesi [entegrasyon notlarını](PROTOCOL_NOTES.md) ve [protokolü](../docs/PROTOCOL.md) inceleyin.

## Test ve Windows paketi

```powershell
.\.venv\Scripts\python.exe -m pip install -r ..\server\requirements.txt "pyinstaller>=6.11,<7"
.\.venv\Scripts\python.exe -m pytest student/tests -q
.\build-student.cmd
.\dist\student\AksuOgrenci\AksuOgrenci.exe --check
```

Testler geçici bir SQLite veritabanı, yerel FastAPI sunucusu ve sahte WebSocket sunucusu kullanır. Sunucu bağımlılıkları yoksa entegrasyon testi, grafik oturumu yoksa Tk testi atlanabilir.

`dist\student\AksuOgrenci` klasörünü içindeki `_internal` ile birlikte taşıyın. `AksuOgrenci.exe` parametresiz açıldığında üç ortam değişkeni de tanımlıysa otomatik bağlanır. Aksi halde bağlantı ekranı açılır. `--check` pencereleri göstermeden yükleme ve oturum geçişlerini sınar. Derleme çıktıları Git'e eklenmez.

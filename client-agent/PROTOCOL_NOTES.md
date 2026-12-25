# Antigravity için entegrasyon notları

## İstemci 1.2 ve sunucu 94240cf

İstemci `extend_request` ve `usb_write_request` mesajlarına sayısal `session_id` ekliyor. Ağ kuyruğu, sunucudan alınan son etkin oturumla uyuşmayan talepleri göndermiyor. Sunucu bu alanı bildirim yükünde saklıyor. Nöbetçi onay verdiğinde de alanın geçerli oturumla karşılaştırılması gerekiyor. Böylece aynı bilgisayara geçen başka bir öğrenciye eski bir süre veya USB izni uygulanması önlenebilir.

- İstemci bağlantıda `Authorization: Bearer` kullanıyor. Sunucu boş anahtarı reddediyor ve istemciye yönetici PIN'i göndermiyor. İstemci HTTP 401/403 alırsa otomatik yeniden bağlanmayı durduruyor.
- İstemci her oturum, ek süre ve USB talebine `request_id` ekliyor. `request_result` yalnızca bekleyen kimlik ve talep türü eşleşirse gösteriliyor. Sunucu onayları hâlâ `session_state` ve `usb_write_grant` ile bildiriyor.
- İstemci `usb_write_until` değerini yeniden bağlantı ve duraklatma sonrasında kullanıyor. Saat dilimi yoksa yerel saat kabul ediliyor.
- Nöbetçi kilitlediğinde sunucu etkin oturumu duraklatıyor. Devam ettirmek için oturumu devam ettirme eylemini kullanın. `power_cmd.unlock` tek başına yeni bir oturum başlatmıyor.

## Açık noktalar

1. Onay ve iptallerde de `request_result` gönderilirse aynı türdeki eski talepler ayırt edilebilir. Sunucu eski talepleri oturum ya da öğrenci değişince geçersiz kılmalı. İstemci yerel takibi oturum bittiğinde veya bağlantı kesildiğinde sıfırlıyor.
2. Sunucu zaman damgalarında saat dilimi belirtmek farklı saat dilimindeki makineler için faydalı olur.
3. Üretimde TLS, cihaz bazında anahtar ve kayıtlı PC kontrolü önerilir. Geriye dönük sorgu parametresi desteği kaldırılana kadar erişim günlüklerinde anahtarları maskeleyin.
4. Panelde USB onayı ile Windows politikasının uygulanmasını ayrı gösterelim. Bu istemci yalnızca onayı gösteriyor. Windows ilkeleri, ekran aktarımı, uygulama kapatma ve dosya temizliği bu sürümde yok. Kütüphane kurallarındaki USB ve otomatik alarm ifadelerini sahadaki özelliklerle eşleştirin.

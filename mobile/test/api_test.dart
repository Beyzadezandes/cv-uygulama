// Ağ istemcisi ve güvenlik kuralları. Sunucu sahte istemciyle taklit edilir; hesaplar yapaydır.
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kariyerizi/api.dart';
import 'package:kariyerizi/models.dart';
import 'package:kariyerizi/pdf.dart';
import 'package:kariyerizi/screens/login.dart';

void main() {
  test('sunucu adresi: uzakta https zorunlu, yerelde http serbest', () {
    expect(Api.normalizeServer('http://127.0.0.1:8000/'), 'http://127.0.0.1:8000');
    expect(Api.normalizeServer('https://ornek.example.test'), 'https://ornek.example.test');
    expect(() => Api.normalizeServer('http://ornek.example.test'), throwsA(isA<ApiException>()));
    expect(() => Api.normalizeServer('ftp://127.0.0.1'), throwsA(isA<ApiException>()));
  });

  test('oturum çerezi saklanır, gönderilir ve 401 ile silinir', () async {
    final store = MemoryKeyStore();
    final seen = <String?>[];
    final client = MockClient((request) async {
      seen.add(request.headers['Cookie']);
      expect(request.headers.containsKey('Origin'), isFalse);
      if (request.url.path == '/auth/login') {
        return http.Response(
          jsonEncode({'id': 'u1', 'email': 'mobil-test@example.test', 'display_name': 'Deneme', 'role': 'user'}),
          200,
          headers: {'set-cookie': 'jm_session=tok123; HttpOnly; Path=/; SameSite=strict', 'content-type': 'application/json'},
        );
      }
      if (request.url.path == '/auth/me') return http.Response('{"detail":"Oturum süresi doldu."}', 401, headers: {'content-type': 'application/json; charset=utf-8'});
      return http.Response('{}', 200);
    });
    final api = Api(store: store, client: client);
    await api.load();
    final user = await api.login('mobil-test@example.test', 'parola-123456');
    expect(user.displayName, 'Deneme');
    await Future<void>.delayed(Duration.zero);
    expect(store.values['session'], 'tok123');

    await expectLater(api.me(), throwsA(isA<ApiException>().having((e) => e.unauthorized, 'unauthorized', true)));
    expect(seen.last, 'jm_session=tok123');
    expect(api.hasSession, isFalse);
    expect(store.values.containsKey('session'), isFalse);
  });

  test('sunucu değişince eski oturum silinir', () async {
    final store = MemoryKeyStore()..values['session'] = 'eski';
    final api = Api(store: store, client: MockClient((_) async => http.Response('{}', 200)));
    await api.load();
    await api.setServer('https://baska.example.test');
    expect(api.hasSession, isFalse);
  });

  test('PKCE: doğrulayıcı 43-128 karakter, meydan okuma S256', () {
    final pair = PkcePair.generate();
    expect(pair.verifier.length, inInclusiveRange(43, 128));
    expect(pair.challenge.length, 43);
    expect(PkcePair.challengeFor(pair.verifier), pair.challenge);
    // RFC 7636 örneği
    expect(PkcePair.challengeFor('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'), 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');
  });

  test('Google başlangıç adresi uygulama meydan okumasını taşır', () {
    final api = Api(store: MemoryKeyStore());
    final url = api.oauthStartUrl('google', 'abc');
    expect(url.toString(), 'http://127.0.0.1:8000/auth/oauth/google/start?app_challenge=abc');
  });

  test('bildirimler yönetici moduna kapalıysa (403) boş liste döner', () async {
    final api = Api(
      store: MemoryKeyStore(),
      client: MockClient((_) async => http.Response('{"detail":"Yalnızca yönetici."}', 403,
          headers: {'content-type': 'application/json; charset=utf-8'})),
    );
    await api.load();
    final n = await api.notifications();
    expect(n.unread, 0);
    expect(n.items, isEmpty);
  });

  test('PDF oturum çereziyle indirilir; hata mesajı Türkçe döner', () async {
    final store = MemoryKeyStore()..values['session'] = 'tok123';
    String? cookie;
    final api = Api(
      store: store,
      client: MockClient((request) async {
        cookie = request.headers['Cookie'];
        if (request.url.path.endsWith('/cv1/pdf')) {
          expect(request.url.queryParameters['download'], 'true');
          return http.Response.bytes(utf8.encode('%PDF-1.7 deneme'), 200, headers: {'content-type': 'application/pdf'});
        }
        return http.Response('{"detail":"Üretilen CV bulunamadı."}', 404,
            headers: {'content-type': 'application/json; charset=utf-8'});
      }),
    );
    await api.load();
    final bytes = await api.pdfBytes('cv1');
    expect(String.fromCharCodes(bytes.sublist(0, 5)), '%PDF-');
    expect(cookie, 'jm_session=tok123');
    await expectLater(api.pdfBytes('yok'),
        throwsA(isA<ApiException>().having((e) => e.message, 'message', 'Üretilen CV bulunamadı.')));
  });

  test('PDF dosya adı güvenli karakterlerden oluşur', () {
    final cv = GeneratedCv(
        id: 'x', company: r'Örnek A/Ş\Grup', jobTitle: 'Yazılım: Geliştirici', status: 'ready', language: 'tr', updatedAt: '', error: '');
    expect(pdfFileName(cv), 'Örnek A Ş Grup - Yazılım Geliştirici - CV.pdf');
  });
}

// Kariyerizin sunucusuyla konuşan istemci.
//
// Web sitesiyle aynı FastAPI uçlarını kullanır. Oturum, sunucunun verdiği `jm_session`
// çerezidir; telefonda şifreli depoda (Android Keystore / iOS Keychain) saklanır.
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

import 'models.dart';

class ApiException implements Exception {
  ApiException(this.message, {this.status = 0});
  final String message;
  final int status;
  bool get unauthorized => status == 401;
  @override
  String toString() => message;
}

/// Oturum ve sunucu adresi için küçük depolama arayüzü (testlerde bellekte tutulur).
abstract class KeyStore {
  Future<String?> read(String key);
  Future<void> write(String key, String? value);
}

class SecureKeyStore implements KeyStore {
  const SecureKeyStore();
  static const _storage = FlutterSecureStorage();
  @override
  Future<String?> read(String key) => _storage.read(key: key);
  @override
  Future<void> write(String key, String? value) =>
      value == null ? _storage.delete(key: key) : _storage.write(key: key, value: value);
}

class MemoryKeyStore implements KeyStore {
  final Map<String, String> values = {};
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> write(String key, String? value) async {
    if (value == null) {
      values.remove(key);
    } else {
      values[key] = value;
    }
  }
}

class Api {
  Api({KeyStore? store, http.Client? client})
      : _store = store ?? const SecureKeyStore(),
        _client = client ?? http.Client();

  /// Emülatörde/USB ile bağlı telefonda `adb reverse tcp:8000 tcp:8000` çalıştırıldığında
  /// telefonun 127.0.0.1:8000 adresi bilgisayardaki sunucuya gider.
  static const defaultServer = 'http://127.0.0.1:8000';
  static const _kServer = 'server_url';
  static const _kSession = 'session';
  static const sessionCookie = 'jm_session';
  static const timeout = Duration(seconds: 30);

  final KeyStore _store;
  final http.Client _client;
  String server = defaultServer;
  String? _session;

  bool get hasSession => _session != null;

  Future<void> load() async {
    server = normalizeServer(await _store.read(_kServer) ?? defaultServer);
    _session = await _store.read(_kSession);
  }

  /// Adresi temizler; yalnızca http/https kabul edilir. Uzak sunucularda https zorunludur.
  static String normalizeServer(String value) {
    var v = value.trim();
    while (v.endsWith('/')) {
      v = v.substring(0, v.length - 1);
    }
    final uri = Uri.tryParse(v);
    if (uri == null || !(uri.scheme == 'http' || uri.scheme == 'https') || uri.host.isEmpty) {
      throw ApiException('Sunucu adresi http:// veya https:// ile başlamalı.');
    }
    if (uri.scheme == 'http' && !_isLocalHost(uri.host)) {
      throw ApiException('Uzak sunucu için https:// kullanın (parola şifresiz gitmesin).');
    }
    return v;
  }

  static bool _isLocalHost(String host) =>
      host == '127.0.0.1' || host == 'localhost' || host == '10.0.2.2' || host == '::1';

  Future<void> setServer(String value) async {
    final normalized = normalizeServer(value);
    if (normalized != server) {
      await _setSession(null); // başka sunucunun oturumu bu sunucuya gönderilmez
    }
    server = normalized;
    await _store.write(_kServer, normalized);
  }

  Future<void> _setSession(String? token) async {
    _session = token;
    await _store.write(_kSession, token);
  }

  Uri uri(String path, [Map<String, dynamic>? query]) {
    final base = Uri.parse(server);
    final params = <String, dynamic>{};
    query?.forEach((k, v) {
      if (v == null) return;
      params[k] = v is List ? v.map((e) => '$e').toList() : '$v';
    });
    return base.replace(path: '${base.path}$path', queryParameters: params.isEmpty ? null : params);
  }

  Map<String, String> get _headers => {
        'Accept': 'application/json',
        if (_session != null) 'Cookie': '$sessionCookie=$_session',
      };

  /// Dil modeli ve ilan çekimi gibi uzun işler için bekleme süresi.
  static const longTimeout = Duration(seconds: 180);

  Future<dynamic> _send(String method, String path,
      {Object? body, Map<String, dynamic>? query, Duration? wait}) async {
    final request = http.Request(method, uri(path, query))..headers.addAll(_headers);
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    http.Response response;
    try {
      response = await http.Response.fromStream(await _client.send(request).timeout(wait ?? timeout));
    } on TimeoutException {
      throw ApiException('Sunucu yanıt vermedi. Bağlantınızı kontrol edin.');
    } catch (_) {
      throw ApiException('Sunucuya ulaşılamadı ($server). Sunucu çalışıyor mu?');
    }
    _captureSession(response);
    final text = utf8.decode(response.bodyBytes, allowMalformed: true);
    dynamic data;
    if (text.isNotEmpty) {
      try {
        data = jsonDecode(text);
      } catch (_) {
        data = null;
      }
    }
    if (response.statusCode >= 400) {
      if (response.statusCode == 401) {
        await _setSession(null);
      }
      throw ApiException(_detail(data) ?? 'İstek başarısız (${response.statusCode}).', status: response.statusCode);
    }
    return data;
  }

  void _captureSession(http.Response response) {
    final raw = response.headers['set-cookie'];
    if (raw == null) return;
    final match = RegExp('$sessionCookie=([^;,]*)').firstMatch(raw);
    if (match == null) return;
    final value = match.group(1)!;
    final cleared = value.isEmpty || RegExp(r'max-age=0', caseSensitive: false).hasMatch(raw);
    _setSession(cleared ? null : value);
  }

  static String? _detail(dynamic data) {
    if (data is Map && data['detail'] != null) {
      final d = data['detail'];
      if (d is String) return d;
      if (d is List && d.isNotEmpty && d.first is Map) return '${d.first['msg']}';
    }
    return null;
  }

  // ------------------------------------------------------------------ Hesap
  Future<AuthStatus> authStatus() async => AuthStatus.fromJson(await _send('GET', '/auth/status'));
  Future<User> me() async => User.fromJson(await _send('GET', '/auth/me'));
  Future<User> login(String email, String password) async =>
      User.fromJson(await _send('POST', '/auth/login', body: {'email': email, 'password': password}));
  Future<User> register(String name, String email, String password) async => User.fromJson(
      await _send('POST', '/auth/register', body: {'display_name': name, 'email': email, 'password': password}));
  Future<User> exchangeAppCode(String code, String verifier) async =>
      User.fromJson(await _send('POST', '/auth/app/exchange', body: {'code': code, 'verifier': verifier}));
  Future<void> logout() async {
    try {
      await _send('POST', '/auth/logout');
    } finally {
      await _setSession(null);
    }
  }

  /// Google / LinkedIn: giriş telefonun tarayıcısında yapılır, sonra uygulamaya döner.
  Uri oauthStartUrl(String provider, String challenge) =>
      uri('/auth/oauth/$provider/start', {'app_challenge': challenge});

  // ------------------------------------------------------------------ Veriler
  Future<Map<String, dynamic>> health() async => Map<String, dynamic>.from(await _send('GET', '/health') ?? {});
  Future<bool> hasBaseCv() async {
    try {
      await _send('GET', '/base-cv');
      return true;
    } on ApiException catch (e) {
      if (e.status == 404) return false;
      rethrow;
    }
  }

  Future<List<Job>> jobs({int limit = 200}) async {
    final data = await _send('GET', '/jobs', query: {'limit': limit});
    return [for (final j in (data as List? ?? const [])) Job.fromJson(Map<String, dynamic>.from(j))];
  }

  Future<JobDetail> job(String id) async =>
      JobDetail.fromJson(Map<String, dynamic>.from(await _send('GET', '/jobs/${Uri.encodeComponent(id)}')));

  Future<Job> pick(String id, String decision) async => Job.fromJson(Map<String, dynamic>.from(
      await _send('PUT', '/jobs/${Uri.encodeComponent(id)}/pick', body: {'decision': decision})));

  /// İlanı Türkçeye çevirir (sunucudaki dil modeliyle; çeviri saklanır, ikinci istek anında döner).
  Future<(String, String)> translate(String id) async {
    final data = Map<String, dynamic>.from(await _send('POST', '/jobs/${Uri.encodeComponent(id)}/translate', wait: longTimeout));
    return ('${data['title'] ?? ''}', '${data['description'] ?? ''}');
  }

  /// "Yeni ilan çek": kaynaklardan yeni ilanları hemen çeker; sonuç mesajını döndürür.
  Future<String> fetchJobsNow() async {
    final data = await _send('POST', '/jobs/fetch-now', wait: longTimeout);
    return data is Map ? '${data['message'] ?? ''}' : '';
  }

  /// İlana özel CV ve kapak yazısı. `provider`: 'crowdai' (dil modeli) ya da 'local' (şablon).
  Future<Tailored> tailor(String jobId, {String provider = 'auto', bool regenerate = false}) async =>
      Tailored.fromJson(Map<String, dynamic>.from(await _send('POST', '/tailor', wait: longTimeout,
          body: {'job_id': jobId, 'provider': provider, 'regenerate': regenerate})));

  Future<List<GeneratedCv>> generatedCvs() async {
    final data = await _send('GET', '/generated-cvs');
    return [for (final j in (data as List? ?? const [])) GeneratedCv.fromJson(Map<String, dynamic>.from(j))];
  }

  /// "İlanlar nasıl saklanır?" bilgilendirmesi bu cihazda bu hesaba gösterildi mi?
  Future<bool> noticeSeen(String userId) async => (await _store.read('notice_jobs_$userId')) == '1';
  Future<void> markNoticeSeen(String userId) => _store.write('notice_jobs_$userId', '1');

  /// Üretilen CV'nin PDF dosyası (oturum çereziyle indirilir).
  Future<Uint8List> pdfBytes(String id) async {
    final request = http.Request('GET', uri('/generated-cvs/${Uri.encodeComponent(id)}/pdf', {'download': 'true'}))
      ..headers.addAll(_headers)
      ..headers['Accept'] = 'application/pdf';
    http.Response response;
    try {
      response = await http.Response.fromStream(await _client.send(request).timeout(timeout));
    } on TimeoutException {
      throw ApiException('Sunucu yanıt vermedi. Bağlantınızı kontrol edin.');
    } catch (_) {
      throw ApiException('Sunucuya ulaşılamadı ($server). Sunucu çalışıyor mu?');
    }
    if (response.statusCode == 401) await _setSession(null);
    if (response.statusCode >= 400) {
      dynamic data;
      try {
        data = jsonDecode(utf8.decode(response.bodyBytes, allowMalformed: true));
      } catch (_) {}
      throw ApiException(_detail(data) ?? 'PDF indirilemedi (${response.statusCode}).', status: response.statusCode);
    }
    return response.bodyBytes;
  }

  Future<GeneratedCv> generateCv(String jobId) async => GeneratedCv.fromJson(
      Map<String, dynamic>.from(await _send('POST', '/generated-cvs', body: {'job_id': jobId}, wait: longTimeout)));

  /// Bildirim merkezi sunucuda yalnızca yönetici moduna açık; normal kullanıcıda (403) boş liste döner,
  /// böylece ana ekranın geri kalanı yüklenmeye devam eder.
  Future<Notifications> notifications() async {
    try {
      return Notifications.fromJson(Map<String, dynamic>.from(await _send('GET', '/notifications', query: {'limit': 30})));
    } on ApiException catch (e) {
      if (e.status == 403) return Notifications(unread: 0, items: const []);
      rethrow;
    }
  }

  Future<void> markNotificationsRead() async => _send('POST', '/notifications/read');
}

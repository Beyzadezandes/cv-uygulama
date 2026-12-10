// Giriş / kayıt ekranı. Google ve LinkedIn düğmeleri her zaman görünür; sunucuda tanımlı değilse pasiftir.
import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:app_links/app_links.dart';
import 'package:crypto/crypto.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../models.dart';
import '../widgets/k_logo.dart';
import '../widgets/ui.dart';

/// Tarayıcıdan dönen kodu yalnızca bu uygulamanın bildiği doğrulayıcıyla kullanılabilir kılar.
class PkcePair {
  PkcePair._(this.verifier, this.challenge);
  final String verifier;
  final String challenge;

  factory PkcePair.generate([Random? random]) {
    final rnd = random ?? Random.secure();
    final bytes = List<int>.generate(48, (_) => rnd.nextInt(256));
    final verifier = base64Url.encode(bytes).replaceAll('=', '');
    return PkcePair._(verifier, challengeFor(verifier));
  }

  static String challengeFor(String verifier) =>
      base64Url.encode(sha256.convert(utf8.encode(verifier)).bytes).replaceAll('=', '');
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.api, required this.onSignedIn});
  final Api api;
  final void Function(User user) onSignedIn;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _register = false;
  bool _busy = false;
  bool _hidePassword = true;
  String? _error;
  AuthStatus? _status;
  PkcePair? _pending;
  StreamSubscription<Uri>? _links;

  static const _allProviders = [('google', 'Google'), ('linkedin', 'LinkedIn')];

  @override
  void initState() {
    super.initState();
    _loadStatus();
    _links = AppLinks().uriLinkStream.listen(_onLink, onError: (_) {});
  }

  @override
  void dispose() {
    _links?.cancel();
    _name.dispose();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _loadStatus() async {
    try {
      final status = await widget.api.authStatus();
      if (mounted) setState(() => _status = status);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final user = _register
          ? await widget.api.register(_name.text.trim(), _email.text.trim(), _password.text)
          : await widget.api.login(_email.text.trim(), _password.text);
      _password.clear();
      widget.onSignedIn(user);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _oauth(String provider) async {
    final pair = PkcePair.generate();
    _pending = pair;
    setState(() => _error = null);
    final ok = await launchUrl(widget.api.oauthStartUrl(provider, pair.challenge), mode: LaunchMode.externalApplication);
    if (!ok && mounted) setState(() => _error = 'Tarayıcı açılamadı.');
  }

  Future<void> _onLink(Uri uri) async {
    if (uri.scheme != 'kariyerizi' || uri.host != 'auth') return;
    final pair = _pending;
    _pending = null;
    final error = uri.queryParameters['error'];
    final code = uri.queryParameters['code'];
    if (error != null || code == null || pair == null) {
      setState(() => _error = error ?? 'Giriş tamamlanamadı. Lütfen tekrar deneyin.');
      return;
    }
    setState(() => _busy = true);
    try {
      widget.onSignedIn(await widget.api.exchangeAppCode(code, pair.verifier));
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Ayrı yönetici girişi: Yönetim Paneli yalnızca web sitesindedir; yönetici adresi tarayıcıda açılır.
  Future<void> _adminLogin() async {
    final url = Uri.parse('${widget.api.server}/#/yonetim');
    final open = await showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      backgroundColor: Palette.pearl,
      builder: (context) {
        final theme = Theme.of(context);
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(22, 0, 22, 20),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                const Icon(Icons.shield_outlined, color: Color(0xFFB4573A)),
                const SizedBox(width: 8),
                Text('Yönetici girişi', style: theme.textTheme.titleLarge),
              ]),
              const SizedBox(height: 10),
              Text(
                'Yönetici girişi kullanıcı girişinden ayrıdır. Yönetim Paneli (kullanıcılar, proxy, bakım) '
                'web sitesindeki yönetici adresinde açılır; yalnızca onaylı yöneticiler girebilir.',
                style: theme.textTheme.bodyMedium?.copyWith(color: Palette.slate.withValues(alpha: 0.75), height: 1.45),
              ),
              const SizedBox(height: 10),
              Text(url.toString(), style: theme.textTheme.bodySmall?.copyWith(fontFamily: 'monospace')),
              const SizedBox(height: 18),
              FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: Palette.peach, foregroundColor: Palette.slate),
                onPressed: () => Navigator.of(context).pop(true),
                icon: const Icon(Icons.open_in_new, size: 18),
                label: const Text('Yönetici girişini tarayıcıda aç'),
              ),
            ]),
          ),
        );
      },
    );
    if (open != true || !mounted) return;
    final ok = await launchUrl(url, mode: LaunchMode.externalApplication);
    if (!ok && mounted) setState(() => _error = 'Tarayıcı açılamadı: $url');
  }

  Future<void> _serverSettings() async {
    final changed = await showServerDialog(context, widget.api);
    if (changed == true) {
      setState(() {
        _status = null;
        _error = null;
      });
      _loadStatus();
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final configured = {for (final p in _status?.providers ?? const <OAuthProvider>[]) p.id};
    final canRegister = _status?.registrationOpen ?? true;
    return Scaffold(
      body: Stack(children: [
        const AmbientBackground(),
        SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 440),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  const Center(child: Hero(tag: 'k-logo', child: KLogo(size: 132, alive: true))),
                  const SizedBox(height: 8),
                  Text('Kariyerizin', textAlign: TextAlign.center, style: theme.textTheme.headlineMedium),
                  const SizedBox(height: 4),
                  Text('Otomatik ilan · AI eşleştirme · İnsan onayı',
                      textAlign: TextAlign.center,
                      style: theme.textTheme.bodySmall?.copyWith(color: Palette.slate.withValues(alpha: 0.6))),
                  const SizedBox(height: 20),
                  GlassCard(
                    child: Form(
                      key: _form,
                      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        SegmentedButton<bool>(
                          segments: [
                            const ButtonSegment(value: false, label: Text('Giriş yap')),
                            ButtonSegment(value: true, label: const Text('Kayıt ol'), enabled: canRegister),
                          ],
                          selected: {_register},
                          onSelectionChanged: (v) => setState(() {
                            _register = v.first;
                            _error = null;
                          }),
                        ),
                        const SizedBox(height: 16),
                        AnimatedSize(
                          duration: const Duration(milliseconds: 250),
                          curve: Curves.easeOutCubic,
                          child: _register
                              ? Padding(
                                  padding: const EdgeInsets.only(bottom: 12),
                                  child: TextFormField(
                                    controller: _name,
                                    textInputAction: TextInputAction.next,
                                    autofillHints: const [AutofillHints.name],
                                    decoration: const InputDecoration(labelText: 'Ad Soyad', prefixIcon: Icon(Icons.person_outline)),
                                    validator: (v) => (v ?? '').trim().isEmpty ? 'Adınızı yazın.' : null,
                                  ),
                                )
                              : const SizedBox(width: double.infinity),
                        ),
                        TextFormField(
                          controller: _email,
                          keyboardType: TextInputType.emailAddress,
                          textInputAction: TextInputAction.next,
                          autofillHints: const [AutofillHints.email],
                          decoration: const InputDecoration(labelText: 'E-posta', prefixIcon: Icon(Icons.mail_outline)),
                          validator: (v) => RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch((v ?? '').trim())
                              ? null
                              : 'Geçerli bir e-posta yazın.',
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _password,
                          obscureText: _hidePassword,
                          textInputAction: TextInputAction.done,
                          autofillHints: [_register ? AutofillHints.newPassword : AutofillHints.password],
                          onFieldSubmitted: (_) => _busy ? null : _submit(),
                          decoration: InputDecoration(
                            labelText: 'Parola',
                            prefixIcon: const Icon(Icons.lock_outline),
                            suffixIcon: IconButton(
                              tooltip: _hidePassword ? 'Parolayı göster' : 'Parolayı gizle',
                              icon: Icon(_hidePassword ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                              onPressed: () => setState(() => _hidePassword = !_hidePassword),
                            ),
                            helperText: _register ? 'En az 8 karakter.' : null,
                          ),
                          validator: (v) {
                            final value = v ?? '';
                            if (value.isEmpty) return 'Parolanızı yazın.';
                            if (_register && value.length < 8) return 'Parola en az 8 karakter olmalı.';
                            return null;
                          },
                        ),
                        if (_error != null) ...[
                          const SizedBox(height: 12),
                          ErrorBanner(message: _error!),
                        ],
                        const SizedBox(height: 16),
                        FilledButton(
                          onPressed: _busy ? null : _submit,
                          child: _busy
                              ? const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))
                              : Text(_register ? 'Hesap oluştur' : 'Giriş yap'),
                        ),
                        const SizedBox(height: 16),
                        Row(children: [
                          const Expanded(child: Divider()),
                          Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 10),
                            child: Text('ya da', style: theme.textTheme.bodySmall),
                          ),
                          const Expanded(child: Divider()),
                        ]),
                        const SizedBox(height: 12),
                        for (final (id, name) in _allProviders) ...[
                          OutlinedButton.icon(
                            onPressed: _busy || !configured.contains(id) ? null : () => _oauth(id),
                            icon: ProviderMark(id: id),
                            label: Text('$name ile ${_register ? 'kaydol' : 'devam et'}'),
                          ),
                          const SizedBox(height: 8),
                        ],
                        if (_status != null && configured.length < _allProviders.length)
                          Text(
                            'Pasif düğmeler için sunucuda Google / LinkedIn anahtarları tanımlı değil.',
                            textAlign: TextAlign.center,
                            style: theme.textTheme.bodySmall?.copyWith(color: Palette.slate.withValues(alpha: 0.55)),
                          ),
                      ]),
                    ),
                  ),
                  const SizedBox(height: 14),
                  // Yönetici girişi kullanıcı girişinden ayrıdır: Yönetim Paneli web sitesindeki
                  // ayrı yönetici adresinde (#/yonetim) açılır.
                  Row(children: [
                    Expanded(
                      child: Text('Yönetici misiniz?',
                          style: theme.textTheme.bodySmall?.copyWith(color: Palette.slate.withValues(alpha: 0.6))),
                    ),
                    OutlinedButton.icon(
                      onPressed: _busy ? null : _adminLogin,
                      style: OutlinedButton.styleFrom(
                        // Temadaki tam genişlik (Size.fromHeight) satırı bozmasın.
                        minimumSize: const Size(0, 44),
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        foregroundColor: const Color(0xFFB4573A),
                        side: BorderSide(color: Palette.peach.withValues(alpha: 0.7)),
                      ),
                      icon: const Icon(Icons.shield_outlined, size: 18),
                      label: const Text('Yönetici girişi'),
                    ),
                  ]),
                  const SizedBox(height: 8),
                  TextButton.icon(
                    onPressed: _serverSettings,
                    icon: const Icon(Icons.dns_outlined, size: 18),
                    label: Text('Sunucu: ${widget.api.server}', overflow: TextOverflow.ellipsis),
                  ),
                ]),
              ),
            ),
          ),
        ),
      ]),
    );
  }
}

// Kariyerizin mobil uygulaması: giriş → kristal K açılışı → uygulama.
import 'package:flutter/material.dart';

import 'api.dart';
import 'models.dart';
import 'screens/home.dart';
import 'screens/intro.dart';
import 'screens/login.dart';
import 'widgets/k_logo.dart';
import 'widgets/ui.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(KariyerizinApp(api: Api()));
}

enum Phase { loading, signedOut, intro, home }

class KariyerizinApp extends StatefulWidget {
  const KariyerizinApp({super.key, required this.api});
  final Api api;

  @override
  State<KariyerizinApp> createState() => _KariyerizinAppState();
}

class _KariyerizinAppState extends State<KariyerizinApp> {
  Phase _phase = Phase.loading;
  User? _user;

  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    try {
      await widget.api.load();
      if (widget.api.hasSession) {
        _user = await widget.api.me();
        _set(Phase.home);
        return;
      }
    } on ApiException {
      // oturum geçersiz ya da sunucuya ulaşılamadı: giriş ekranı açılır
    }
    _set(Phase.signedOut);
  }

  void _set(Phase phase) {
    if (mounted) setState(() => _phase = phase);
  }

  void _signedIn(User user) {
    _user = user;
    _set(Phase.intro); // K açılışı her girişten sonra oynar
  }

  void _signOut() {
    _user = null;
    _set(Phase.signedOut);
  }

  @override
  Widget build(BuildContext context) {
    final Widget screen = switch (_phase) {
      Phase.loading => const Scaffold(
          key: ValueKey('loading'),
          backgroundColor: Palette.pearl,
          body: Center(child: KLogo(size: 96, alive: true)),
        ),
      Phase.signedOut => LoginScreen(key: const ValueKey('login'), api: widget.api, onSignedIn: _signedIn),
      Phase.intro => IntroScreen(
          key: const ValueKey('intro'),
          name: _user?.displayName ?? '',
          onDone: () => _set(Phase.home),
        ),
      Phase.home => HomeScreen(
          key: ValueKey('home-${_user!.id}'),
          api: widget.api,
          user: _user!,
          onSignOut: _signOut,
          onReplayIntro: () => _set(Phase.intro),
        ),
    };
    return MaterialApp(
      title: 'Kariyerizin',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: AnimatedSwitcher(
        duration: const Duration(milliseconds: 600),
        switchInCurve: Curves.easeOutCubic,
        transitionBuilder: (child, anim) => FadeTransition(
          opacity: anim,
          child: ScaleTransition(scale: Tween(begin: 0.98, end: 1.0).animate(anim), child: child),
        ),
        child: screen,
      ),
    );
  }
}

// Ortak arayüz parçaları: tema, cam kart, yaşayan arka plan, giriş animasyonu, hata bandı.
import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/cupertino.dart' show CupertinoPageTransitionsBuilder;
import 'package:flutter/material.dart';

import '../api.dart';
import 'k_logo.dart';

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: Palette.aqua,
    primary: const Color(0xFF3E8F93),
    surface: Palette.pearl,
    brightness: Brightness.light,
  );
  final radius = BorderRadius.circular(14);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: Palette.pearl,
    textTheme: Typography.blackMountainView.apply(bodyColor: Palette.slate, displayColor: Palette.slate).copyWith(
          headlineMedium: const TextStyle(fontWeight: FontWeight.w800, letterSpacing: -0.5, color: Palette.slate),
          titleLarge: const TextStyle(fontWeight: FontWeight.w700, color: Palette.slate),
        ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white.withValues(alpha: 0.75),
      border: OutlineInputBorder(borderRadius: radius),
      enabledBorder: OutlineInputBorder(borderRadius: radius, borderSide: BorderSide(color: Palette.slate.withValues(alpha: 0.12))),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50), shape: RoundedRectangleBorder(borderRadius: radius)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48), shape: RoundedRectangleBorder(borderRadius: radius)),
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      color: Colors.white.withValues(alpha: 0.82),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18), side: BorderSide(color: Palette.slate.withValues(alpha: 0.06))),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
      TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
    }),
  );
}

/// Yavaşça kayan, nefes alan renkli ışıklar (web'deki "canlı arayüz" arka planı).
class AmbientBackground extends StatefulWidget {
  const AmbientBackground({super.key});
  @override
  State<AmbientBackground> createState() => _AmbientBackgroundState();
}

class _AmbientBackgroundState extends State<AmbientBackground> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(seconds: 18))..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Positioned.fill(
      child: IgnorePointer(
        child: RepaintBoundary(
          child: AnimatedBuilder(
            animation: _c,
            builder: (_, __) {
              final t = reduce ? 0.0 : _c.value * 2 * math.pi;
              return CustomPaint(painter: _AmbientPainter(t));
            },
          ),
        ),
      ),
    );
  }
}

class _AmbientPainter extends CustomPainter {
  _AmbientPainter(this.t);
  final double t;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = Palette.pearl);
    void blob(Offset c, double r, Color color) {
      canvas.drawCircle(
        c,
        r,
        Paint()
          ..shader = RadialGradient(colors: [color, color.withValues(alpha: 0)])
              .createShader(Rect.fromCircle(center: c, radius: r)),
      );
    }

    final w = size.width, h = size.height;
    blob(Offset(w * (0.15 + 0.08 * math.sin(t)), h * (0.18 + 0.05 * math.cos(t))), w * 0.75, Palette.aqua.withValues(alpha: 0.22));
    blob(Offset(w * (0.9 + 0.06 * math.cos(t * 1.3)), h * (0.45 + 0.06 * math.sin(t))), w * 0.7, Palette.lavender.withValues(alpha: 0.18));
    blob(Offset(w * (0.35 + 0.07 * math.sin(t * 0.7)), h * (0.95 + 0.03 * math.cos(t))), w * 0.7, Palette.peach.withValues(alpha: 0.16));
  }

  @override
  bool shouldRepaint(_AmbientPainter old) => old.t != t;
}

class GlassCard extends StatelessWidget {
  const GlassCard({super.key, required this.child, this.padding = const EdgeInsets.all(20)});
  final Widget child;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(22),
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 18, sigmaY: 18),
        child: Container(
          padding: padding,
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.72),
            borderRadius: BorderRadius.circular(22),
            border: Border.all(color: Colors.white.withValues(alpha: 0.9)),
            boxShadow: [BoxShadow(color: Palette.slate.withValues(alpha: 0.08), blurRadius: 30, offset: const Offset(0, 12))],
          ),
          child: child,
        ),
      ),
    );
  }
}

/// Liste öğelerinin sırayla yükselerek belirmesi.
class RiseIn extends StatelessWidget {
  const RiseIn({super.key, required this.child, this.index = 0});
  final Widget child;
  final int index;

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduce) return child;
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: Duration(milliseconds: 420 + math.min(index, 8) * 60),
      curve: Curves.easeOutCubic,
      builder: (_, t, c) => Opacity(opacity: t, child: Transform.translate(offset: Offset(0, (1 - t) * 18), child: c)),
      child: child,
    );
  }
}

class ErrorBanner extends StatelessWidget {
  const ErrorBanner({super.key, required this.message, this.onRetry});
  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(color: scheme.errorContainer, borderRadius: BorderRadius.circular(12)),
      child: Row(children: [
        Icon(Icons.error_outline, color: scheme.onErrorContainer, size: 20),
        const SizedBox(width: 8),
        Expanded(child: Text(message, style: TextStyle(color: scheme.onErrorContainer))),
        if (onRetry != null) TextButton(onPressed: onRetry, child: const Text('Tekrar dene')),
      ]),
    );
  }
}

class ProviderMark extends StatelessWidget {
  const ProviderMark({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context) {
    final linkedin = id == 'linkedin';
    return Container(
      width: 22,
      height: 22,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: linkedin ? const Color(0xFF0A66C2) : Colors.white,
        borderRadius: BorderRadius.circular(linkedin ? 4 : 11),
        border: linkedin ? null : Border.all(color: Colors.black12),
      ),
      child: Text(
        linkedin ? 'in' : 'G',
        style: TextStyle(
          fontWeight: FontWeight.w800,
          fontSize: 12,
          color: linkedin ? Colors.white : const Color(0xFF4285F4),
        ),
      ),
    );
  }
}

/// Sunucu adresini değiştirme penceresi. Değiştiyse `true` döner.
Future<bool?> showServerDialog(BuildContext context, Api api) {
  final controller = TextEditingController(text: api.server);
  String? error;
  return showDialog<bool>(
    context: context,
    builder: (context) => StatefulBuilder(
      builder: (context, setState) => AlertDialog(
        title: const Text('Sunucu adresi'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          TextField(
            controller: controller,
            keyboardType: TextInputType.url,
            decoration: InputDecoration(labelText: 'Adres', errorText: error, hintText: Api.defaultServer),
          ),
          const SizedBox(height: 10),
          const Text(
            'Bilgisayardaki sunucu için telefonu USB ile bağlayıp '
            '"adb reverse tcp:8000 tcp:8000" çalıştırın ve 127.0.0.1:8000 kullanın. '
            'Yayındaki sunucu için https:// adresini yazın.',
            style: TextStyle(fontSize: 12.5),
          ),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Vazgeç')),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(88, 40)),
            onPressed: () async {
              final before = api.server;
              try {
                await api.setServer(controller.text);
                if (context.mounted) Navigator.pop(context, api.server != before);
              } on ApiException catch (e) {
                setState(() => error = e.message);
              }
            },
            child: const Text('Kaydet'),
          ),
        ],
      ),
    ),
  );
}

/// "Onaylandı" penceresi: bir kayıt sunucuda başarıyla tamamlandığında gösterilir (web ile aynı).
Future<void> showConfirmedDialog(
  BuildContext context, {
  required String message,
  List<(String, String)> facts = const [],
}) {
  return showDialog<void>(
    context: context,
    builder: (context) {
      final theme = Theme.of(context);
      return AlertDialog(
        backgroundColor: Palette.pearl,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        contentPadding: const EdgeInsets.fromLTRB(22, 26, 22, 8),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(color: const Color(0xFF2E9E6E).withValues(alpha: 0.14), shape: BoxShape.circle),
            child: const Icon(Icons.check_rounded, color: Color(0xFF2E9E6E), size: 30),
          ),
          const SizedBox(height: 14),
          Text('Onaylandı', style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Text(message,
              textAlign: TextAlign.center,
              style: theme.textTheme.bodyMedium?.copyWith(color: Palette.slate.withValues(alpha: 0.7), height: 1.45)),
          if (facts.isNotEmpty) ...[
            const SizedBox(height: 16),
            Row(children: [
              for (final (label, value) in facts)
                Expanded(
                  child: Container(
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    decoration: BoxDecoration(
                      color: Palette.aqua.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Column(children: [
                      Text(label, style: theme.textTheme.labelSmall?.copyWith(color: Palette.slate.withValues(alpha: 0.6))),
                      const SizedBox(height: 2),
                      Text(value, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                    ]),
                  ),
                ),
            ]),
          ],
        ]),
        actionsPadding: const EdgeInsets.fromLTRB(22, 8, 22, 20),
        actions: [
          SizedBox(
            width: double.infinity,
            child: FilledButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Tamam')),
          ),
        ],
      );
    },
  );
}

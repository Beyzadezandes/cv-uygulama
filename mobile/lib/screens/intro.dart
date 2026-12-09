// Giriş yaptıktan sonra oynayan kristal K açılışı. "Geç" ya da Geri tuşu doğrudan uygulamaya geçer.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../widgets/k_logo.dart';

class IntroScreen extends StatefulWidget {
  const IntroScreen({super.key, required this.name, required this.onDone});
  final String name;
  final VoidCallback onDone;

  @override
  State<IntroScreen> createState() => _IntroScreenState();
}

class _IntroScreenState extends State<IntroScreen> with TickerProviderStateMixin {
  late final AnimationController _play =
      AnimationController(vsync: this, duration: const Duration(milliseconds: 3400));
  late final AnimationController _life =
      AnimationController(vsync: this, duration: const Duration(seconds: 6))..repeat();
  Offset _tilt = Offset.zero;
  bool _done = false;

  @override
  void initState() {
    super.initState();
    _play.addStatusListener((s) {
      if (s == AnimationStatus.completed) {
        HapticFeedback.lightImpact();
        Future.delayed(const Duration(milliseconds: 1100), _finish);
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final reduce = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
      reduce ? _play.value = 1 : _play.forward();
      if (reduce) Future.delayed(const Duration(milliseconds: 900), _finish);
    });
  }

  void _finish() {
    if (_done || !mounted) return;
    _done = true;
    widget.onDone();
  }

  @override
  void dispose() {
    _play.dispose();
    _life.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) => _finish(),
      child: Scaffold(
        backgroundColor: Palette.pearl,
        body: GestureDetector(
          onPanUpdate: (d) {
            final size = MediaQuery.sizeOf(context);
            setState(() => _tilt = Offset(
                  (d.localPosition.dx / size.width - 0.5) * 2,
                  (d.localPosition.dy / size.height - 0.5) * 2,
                ));
          },
          onPanEnd: (_) => setState(() => _tilt = Offset.zero),
          child: Stack(
            fit: StackFit.expand,
            children: [
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: RadialGradient(
                    center: Alignment(0.2, -0.3),
                    radius: 1.1,
                    colors: [Color(0xFFEAF6F6), Palette.pearl],
                  ),
                ),
              ),
              Center(
                child: Padding(
                  padding: const EdgeInsets.all(28),
                  child: AspectRatio(
                    aspectRatio: 1,
                    child: AnimatedBuilder(
                      animation: Listenable.merge([_play, _life]),
                      builder: (_, __) => CustomPaint(
                        painter: KPainter(progress: _play.value, life: _life.value, tilt: _tilt),
                      ),
                    ),
                  ),
                ),
              ),
              Positioned(
                left: 24,
                right: 24,
                bottom: 72,
                child: AnimatedBuilder(
                  animation: _play,
                  builder: (_, __) {
                    final t = ((_play.value - 0.75) / 0.25).clamp(0.0, 1.0);
                    return Opacity(
                      opacity: t,
                      child: Transform.translate(
                        offset: Offset(0, (1 - t) * 16),
                        child: Column(children: [
                          Text('Hoş geldin${widget.name.isEmpty ? '' : ', ${widget.name}'}',
                              textAlign: TextAlign.center,
                              style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                          const SizedBox(height: 6),
                          Text('Her adım bir iz bırakır.',
                              textAlign: TextAlign.center,
                              style: theme.textTheme.bodyMedium?.copyWith(color: Palette.slate.withValues(alpha: 0.6))),
                        ]),
                      ),
                    );
                  },
                ),
              ),
              SafeArea(
                child: Align(
                  alignment: Alignment.topRight,
                  child: Padding(
                    padding: const EdgeInsets.all(8),
                    child: TextButton(onPressed: _finish, child: const Text('Geç')),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

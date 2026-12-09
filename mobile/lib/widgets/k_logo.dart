// Kristal "K" logosu ve giriş sonrası açılış animasyonu.
// Geometri web sitesindeki ui/src/components/brand/kGeometry.ts ile aynıdır (1920×1920 tuval).
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

class Palette {
  static const pearl = Color(0xFFFAF8F4);
  static const slate = Color(0xFF1A2130);
  static const aqua = Color(0xFF62B5B8);
  static const lavender = Color(0xFF8591C8);
  static const peach = Color(0xFFE59379);
  static const ice = Color(0xFFEAF8F8);
}

class _Shape {
  const _Shape(this.points, this.from, this.to, this.edge);
  final List<Offset> points;
  final Color from;
  final Color to;
  final Color edge;

  Offset get centroid {
    var x = 0.0, y = 0.0;
    for (final p in points) {
      x += p.dx;
      y += p.dy;
    }
    return Offset(x / points.length, y / points.length);
  }
}

const _column = _Shape([
  Offset(583, 285), Offset(735, 285), Offset(838, 395), Offset(838, 640), Offset(598, 800), Offset(583, 790),
], Color(0xFFBFE8E8), Color(0xFFAEB6E6), Color(0xFF62A9B4));

const _leg = _Shape([
  Offset(988, 962), Offset(1160, 820), Offset(1490, 1222), Offset(1475, 1250), Offset(1213, 1250),
], Color(0xFFC5CBEE), Color(0xFFF2B49C), Color(0xFFC98B7C));

const _stones = <_Shape>[
  _Shape([Offset(440, 1215), Offset(483, 1105), Offset(510, 1095), Offset(790, 1115), Offset(810, 1137), Offset(808, 1235), Offset(780, 1250), Offset(462, 1250)],
      Color(0xFFB9E6E4), Color(0xFFF2BCA6), Color(0xFF6FB3B3)),
  _Shape([Offset(520, 1018), Offset(578, 930), Offset(605, 920), Offset(855, 967), Offset(866, 997), Offset(822, 1078), Offset(530, 1050)],
      Color(0xFFBEE7E6), Color(0xFFEDB9A8), Color(0xFF6FB0B4)),
  _Shape([Offset(652, 855), Offset(668, 815), Offset(750, 785), Offset(962, 846), Offset(967, 880), Offset(895, 938), Offset(665, 885)],
      Color(0xFFC2E6EC), Color(0xFFC6BCE8), Color(0xFF7C97C4)),
  _Shape([Offset(817, 735), Offset(910, 685), Offset(1105, 745), Offset(1106, 775), Offset(1025, 828), Offset(822, 765)],
      Color(0xFFCCD2F1), Color(0xFFB9C0EA), Color(0xFF7D86C2)),
  _Shape([Offset(982, 640), Offset(1062, 602), Offset(1245, 650), Offset(1247, 680), Offset(1177, 732), Offset(985, 662)],
      Color(0xFFCCD2F1), Color(0xFFC4D3F0), Color(0xFF7D86C2)),
  _Shape([Offset(1118, 557), Offset(1183, 516), Offset(1356, 545), Offset(1357, 575), Offset(1303, 625), Offset(1123, 582)],
      Color(0xFFC9D4F1), Color(0xFFB4E2E2), Color(0xFF6FAFB4)),
  _Shape([Offset(1215, 470), Offset(1263, 428), Offset(1417, 437), Offset(1420, 467), Offset(1393, 512), Offset(1218, 490)],
      Color(0xFFC2E9E8), Color(0xFFA9DEDE), Color(0xFF62B5B8)),
];

const _starCenter = Offset(1365, 284);
const _view = Rect.fromLTWH(420, 150, 1100, 1120);

double _ease(double t) => t <= 0 ? 0 : (t >= 1 ? 1 : 1 - math.pow(1 - t, 3).toDouble());
double _seg(double t, double a, double b) => ((t - a) / (b - a)).clamp(0.0, 1.0);

/// [progress] 0→1 açılış (ayak izleri basamakları yakar, sütun ve bacak yükselir, yıldız doğar);
/// [life] sürekli dönen saat (hafif salınım, yıldız nabzı, parıltı).
class KPainter extends CustomPainter {
  KPainter({this.progress = 1, this.life = 0, this.tilt = Offset.zero});
  final double progress;
  final double life;
  final Offset tilt;

  @override
  void paint(Canvas canvas, Size size) {
    final scale = math.min(size.width / _view.width, size.height / _view.height);
    canvas.save();
    canvas.translate(
      (size.width - _view.width * scale) / 2 - _view.left * scale,
      (size.height - _view.height * scale) / 2 - _view.top * scale,
    );
    canvas.scale(scale);
    final sway = math.sin(life * 2 * math.pi) * 6 + tilt.dx * 14;
    final bob = math.cos(life * 2 * math.pi) * 4 + tilt.dy * 10;

    // Zemin gölgesi
    final shadow = Paint()
      ..color = Palette.slate.withValues(alpha: 0.10 * _ease(progress))
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 26);
    canvas.drawOval(Rect.fromCenter(center: const Offset(965, 1262), width: 1080, height: 54), shadow);

    // Basamaklar: alttan üste, her biri bir ayak iziyle yanar.
    for (var i = 0; i < _stones.length; i++) {
      final t = _ease(_seg(progress, 0.05 + i * 0.07, 0.17 + i * 0.07));
      if (t <= 0) continue;
      final stone = _stones[i];
      final lift = (1 - t) * 60;
      final wave = math.sin(life * 2 * math.pi + i * 0.6) * 3;
      _drawShape(canvas, stone, Offset(sway * (i / 7), -lift + wave * (progress >= 1 ? 1 : 0)), t);
      // ayak izi: basamak yandığı anda beliren yumuşak gölge
      final step = _seg(progress, 0.08 + i * 0.07, 0.30 + i * 0.07);
      if (step > 0 && step < 1) {
        final c = stone.centroid + Offset(-4 + sway * (i / 7), -14 - lift);
        final foot = Paint()
          ..color = Palette.slate.withValues(alpha: 0.22 * math.sin(step * math.pi))
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 5);
        canvas.drawOval(Rect.fromCenter(center: c + Offset(i.isEven ? -16 : 16, 0), width: 26, height: 40), foot);
      }
    }

    // Sütun ve bacak
    final col = _ease(_seg(progress, 0.55, 0.78));
    if (col > 0) _drawShape(canvas, _column, Offset(sway * 0.4, (1 - col) * 120 + bob * 0.5), col);
    final leg = _ease(_seg(progress, 0.62, 0.85));
    if (leg > 0) _drawShape(canvas, _leg, Offset(sway * 0.8 + (1 - leg) * 90, bob * 0.3), leg);

    // Yıldız: doğar, döner, nabız atar
    final star = _ease(_seg(progress, 0.78, 1.0));
    if (star > 0) {
      final pulse = 1 + math.sin(life * 4 * math.pi) * 0.06;
      final center = _starCenter + Offset(sway, bob);
      final glow = Paint()
        ..shader = ui.Gradient.radial(center, 260 * star, [
          Palette.aqua.withValues(alpha: 0.30 * star),
          Palette.aqua.withValues(alpha: 0),
        ]);
      canvas.drawCircle(center, 260 * star, glow);
      canvas.save();
      canvas.translate(center.dx, center.dy);
      canvas.rotate((1 - star) * math.pi + math.sin(life * 2 * math.pi) * 0.08);
      canvas.scale(star * pulse * 1.75);
      final path = Path();
      for (var i = 0; i < 8; i++) {
        final a = -math.pi / 2 + i * math.pi / 4;
        final r = i.isEven ? (i % 4 == 0 ? 114.0 : 110.0) : 26.0;
        final p = Offset(math.cos(a) * r, math.sin(a) * r);
        i == 0 ? path.moveTo(p.dx, p.dy) : path.lineTo(p.dx, p.dy);
      }
      path.close();
      canvas.drawPath(
          path,
          Paint()
            ..shader = ui.Gradient.linear(const Offset(-114, -114), const Offset(114, 114),
                [Palette.ice, Palette.aqua, Palette.lavender], [0, 0.55, 1]));
      canvas.drawPath(path, Paint()..style = PaintingStyle.stroke..strokeWidth = 4..color = Colors.white.withValues(alpha: 0.8));
      canvas.restore();
    }
    canvas.restore();
  }

  void _drawShape(Canvas canvas, _Shape s, Offset shift, double opacity) {
    final path = Path()..addPolygon([for (final p in s.points) p + shift], true);
    final bounds = path.getBounds();
    canvas.drawPath(
      path,
      Paint()
        ..shader = ui.Gradient.linear(bounds.topLeft, bounds.bottomRight, [
          s.from.withValues(alpha: opacity),
          s.to.withValues(alpha: opacity),
        ]),
    );
    // iç yüzey (kristal parıltısı)
    final c = s.centroid + shift;
    final inner = Path()
      ..addPolygon([for (final p in s.points) c + (p + shift - c) * 0.62 + const Offset(-6, -8)], true);
    canvas.drawPath(inner, Paint()..color = Colors.white.withValues(alpha: 0.28 * opacity));
    canvas.drawPath(
        path,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 5
          ..strokeJoin = StrokeJoin.round
          ..color = s.edge.withValues(alpha: 0.85 * opacity));
  }

  @override
  bool shouldRepaint(KPainter old) => old.progress != progress || old.life != life || old.tilt != tilt;
}

/// Durağan logo (giriş ekranı, üst çubuk). [alive] ise hafifçe salınır.
class KLogo extends StatefulWidget {
  const KLogo({super.key, this.size = 40, this.alive = false});
  final double size;
  final bool alive;

  @override
  State<KLogo> createState() => _KLogoState();
}

class _KLogoState extends State<KLogo> with SingleTickerProviderStateMixin {
  late final AnimationController _life =
      AnimationController(vsync: this, duration: const Duration(seconds: 6));

  @override
  void initState() {
    super.initState();
    if (widget.alive) _life.repeat();
  }

  @override
  void dispose() {
    _life.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return RepaintBoundary(
      child: SizedBox.square(
        dimension: widget.size,
        child: AnimatedBuilder(
          animation: _life,
          builder: (_, __) => CustomPaint(painter: KPainter(life: reduce ? 0 : _life.value)),
        ),
      ),
    );
  }
}

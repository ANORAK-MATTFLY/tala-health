import 'package:flutter/material.dart';

import 'theme.dart';

/// The mark of TALA Health (branding/mark.svg): a breast as a mammogram shows it, with the spot to look at.
class TalaMark extends StatelessWidget {
  const TalaMark({super.key, this.size = 32});

  final double size;

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'TALA Health',
    image: true,
    child: CustomPaint(size: Size.square(size), painter: _MarkPainter(context.tala, Theme.of(context).brightness)),
  );
}

class _MarkPainter extends CustomPainter {
  _MarkPainter(this.c, this.brightness);

  final TalaColors c;
  final Brightness brightness;

  static const amber = Color(0xFFF5A524);

  @override
  void paint(Canvas canvas, Size size) {
    final dark = brightness == Brightness.dark;
    final ground = dark ? const Color(0xFF5C9BFF) : const Color(0xFF1B5FCF);
    final breast = dark ? const Color(0xFF0F1218) : Colors.white;
    canvas.scale(size.width / 64);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(0, 0, 64, 64), const Radius.circular(15)), Paint()..color = ground);
    // The half-disc: from (20, 10) to (20, 54), bulging to the right.
    canvas.drawPath(
      Path()
        ..moveTo(20, 10)
        ..arcToPoint(const Offset(20, 54), radius: const Radius.circular(22))
        ..close(),
      Paint()..color = breast,
    );
    if (size.width > 32) {
      canvas.drawCircle(
        const Offset(29, 37),
        8.5,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.5
          ..color = ground,
      );
    }
    canvas.drawCircle(const Offset(29, 37), size.width > 32 ? 4 : 6, Paint()..color = amber);
  }

  @override
  bool shouldRepaint(_MarkPainter old) => old.c != c || old.brightness != brightness;
}

/// The mark and the name, as at the top of the app.
class TalaLogo extends StatelessWidget {
  const TalaLogo({super.key, this.size = 24});

  /// Of the name; the mark follows.
  final double size;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        TalaMark(size: size * 4 / 3),
        const SizedBox(width: 10),
        Text.rich(
          TextSpan(
            style: TextStyle(
                fontFamily: displayFont, fontSize: size, fontWeight: FontWeight.w700, letterSpacing: 1, color: c.text),
            children: [
              const TextSpan(text: 'TALA '),
              TextSpan(
                text: 'Health',
                style: TextStyle(color: c.accent, fontWeight: FontWeight.w500, letterSpacing: 0),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

import 'package:flutter/material.dart';

import 'theme.dart';

class TalaLogo extends StatelessWidget {
  const TalaLogo({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Text.rich(TextSpan(style: const TextStyle(fontSize: 24), children: [
        const TextSpan(text: 'TALA '),
        TextSpan(text: 'Health', style: TextStyle(color: c.accent, fontWeight: FontWeight.w500)),
      ])),
      const SizedBox(width: 6),
      Icon(Icons.local_hospital_rounded, color: c.accent),
    ]);
  }
}

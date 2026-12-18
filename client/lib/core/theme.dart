import 'package:flutter/material.dart';

/// The typeface of the logo, for titles and large figures. Bundled: hospitals are offline.
const displayFont = 'Space Grotesk';

/// TALA colours, in light and dark.
@immutable
class TalaColors extends ThemeExtension<TalaColors> {
  const TalaColors({
    required this.bg,
    required this.surface,
    required this.border,
    required this.text,
    required this.text2,
    required this.accent,
    required this.accentSoft,
    required this.errInk,
    required this.errBg,
    required this.okInk,
    required this.warnInk,
    required this.warnBg,
    required this.alert,
    required this.alertInk,
  });

  final Color bg, surface, border, text, text2, accent, accentSoft, errInk, errBg, okInk, warnInk, warnBg;

  /// The logo's amber, kept for one thing: what the model asks to look at. [alertInk] is for text.
  final Color alert, alertInk;

  static const light = TalaColors(
    bg: Color(0xFFF7F8FB),
    surface: Colors.white,
    border: Color(0xFFE3E6EE),
    text: Color(0xFF141C33),
    text2: Color(0xFF5D6476),
    accent: Color(0xFF1B5FCF),
    accentSoft: Color(0xFFEAF1FD),
    errInk: Color(0xFF9B1C1C),
    errBg: Color(0xFFFDECEB),
    okInk: Color(0xFF0A6B1C),
    warnInk: Color(0xFF7A5200),
    warnBg: Color(0xFFFFF6E0),
    alert: Color(0xFFF5A524),
    alertInk: Color(0xFF8A4B00),
  );

  static const dark = TalaColors(
    bg: Color(0xFF0F1218),
    surface: Color(0xFF171C26),
    border: Color(0xFF283040),
    text: Color(0xFFEEF1F6),
    text2: Color(0xFF9AA3B5),
    accent: Color(0xFF5C9BFF),
    accentSoft: Color(0xFF15233B),
    errInk: Color(0xFFF19A9A),
    errBg: Color(0xFF331515),
    okInk: Color(0xFF5FD072),
    warnInk: Color(0xFFF2C45A),
    warnBg: Color(0xFF2D2410),
    alert: Color(0xFFF5A524),
    alertInk: Color(0xFFF5A524),
  );

  @override
  TalaColors copyWith() => this;

  @override
  TalaColors lerp(TalaColors? other, double t) => t < 0.5 ? this : (other ?? this);
}

extension TalaTheme on BuildContext {
  TalaColors get tala => Theme.of(this).extension<TalaColors>()!;
}

ThemeData buildTheme(Brightness brightness) {
  final c = brightness == Brightness.light ? TalaColors.light : TalaColors.dark;
  final base = ThemeData(
    useMaterial3: true,
    brightness: brightness,
    colorScheme: ColorScheme.fromSeed(
      seedColor: c.accent,
      brightness: brightness,
      surface: c.surface,
      primary: c.accent,
      onPrimary: brightness == Brightness.light ? Colors.white : const Color(0xFF0F1218),
      secondaryContainer: c.accentSoft,
      onSecondaryContainer: c.accent,
    ),
    scaffoldBackgroundColor: c.bg,
    extensions: [c],
  );
  return base.copyWith(
    textTheme: _titles(base.textTheme.apply(bodyColor: c.text, displayColor: c.text)),
    appBarTheme: AppBarTheme(
      backgroundColor: c.surface,
      surfaceTintColor: Colors.transparent,
      titleTextStyle: TextStyle(fontFamily: displayFont, fontSize: 20, fontWeight: FontWeight.w700, color: c.text),
    ),
    dividerColor: c.border,
    cardTheme: CardThemeData(
      color: c.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: BorderSide(color: c.border)),
    ),
  );
}

/// Titles, of screens and dialogs, in the logo's typeface.
TextTheme _titles(TextTheme t) {
  TextStyle? title(TextStyle? s) => s?.copyWith(fontFamily: displayFont, fontWeight: FontWeight.w700);
  return t.copyWith(
    headlineLarge: title(t.headlineLarge),
    headlineMedium: title(t.headlineMedium),
    headlineSmall: title(t.headlineSmall),
    titleLarge: title(t.titleLarge),
  );
}

/// The title of a screen or of a card.
TextStyle heading(double size) =>
    TextStyle(fontFamily: displayFont, fontSize: size, fontWeight: FontWeight.w700, height: 1.2);

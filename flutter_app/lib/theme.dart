import 'package:flutter/material.dart';

// ---- Ferovia brand palette (ferovia_brand/README.txt) ------------------------------------------------------------
const brandNavy = Color(0xFF0A2540);
const brandNavy2 = Color(0xFF0E2F4F);
const brandTeal = Color(0xFF2A9D8F);
const brandTealLight = Color(0xFF45B3A4);
const brandSlate = Color(0xFF64748B);
const brandMist = Color(0xFFF1F5F9);
const brandLine = Color(0xFFE2E8F0);

const navyBackground = brandNavy;
const navySurface = brandNavy2;
const navySurfaceVariant = Color(0xFF1B3A5A); // navy 2 with a little white, for fields and nested cards
const navyBorder = Color(0xFF2B4A69); // slate over navy 2
const tealPrimary = brandTeal;
const tealOnPrimary = brandNavy;
const skySecondary = Color(0xFF38BDF8);
const indigoTertiary = Color(0xFF818CF8);
const textPrimary = Color(0xFFF8FAFC);
const textSecondary = Color(0xFFCBD5E1);
const textMuted = Color(0xFF94A3B8);
const violetAccent = Color(0xFFA78BFA);
const amberAccent = Color(0xFFFBBF24);
const coralAccent = Color(0xFFFB7185);

// ---- status colours: green OK, amber warning, red alert ----------------------------------------------------------
const statusSuccess = Color(0xFF22C55E);
const statusWarning = Color(0xFFF59E0B);
const statusCritical = Color(0xFFEF4444);
const statusInfo = Color(0xFF38BDF8);

const chartPalette = [tealPrimary, amberAccent, violetAccent, coralAccent];

Color statusColor(String status) {
  switch (status.toLowerCase()) {
    case 'planned':
      return skySecondary;
    case 'prepared':
      return statusInfo;
    case 'downstream':
      return amberAccent;
    case 'released':
      return statusSuccess;
    case 'active':
      return tealPrimary;
    case 'paused':
      return amberAccent;
    case 'completed':
      return violetAccent;
    case 'aborted':
      return coralAccent;
    default:
      return textMuted;
  }
}

/// green = OK, amber = warning, red = alert
Color severityColor(String severity) {
  switch (severity.toLowerCase()) {
    case 'critical':
    case 'high':
    case 'alert':
      return statusCritical;
    case 'warning':
    case 'medium':
      return statusWarning;
    case 'ok':
    case 'low':
      return statusSuccess;
    default:
      return statusInfo;
  }
}

/// Surface colours that change between dark and light. Use `context.fx` instead of the raw constants above, so a
/// screen looks right in both themes.
class FxColors extends ThemeExtension<FxColors> {
  final Color background, surface, surfaceAlt, border, text, textSecondary, textMuted, shadow, accent;
  final bool dark;
  const FxColors({
    required this.background,
    required this.surface,
    required this.surfaceAlt,
    required this.border,
    required this.text,
    required this.textSecondary,
    required this.textMuted,
    required this.shadow,
    required this.accent,
    required this.dark,
  });

  static const darkColors = FxColors(
    background: navyBackground,
    surface: navySurface,
    surfaceAlt: navySurfaceVariant,
    border: navyBorder,
    text: brandMist,
    textSecondary: brandLine,
    textMuted: Color(0xFF9BA9BC), // slate lifted so it reads on navy
    shadow: Color(0x66000000),
    accent: brandTealLight,
    dark: true,
  );

  static const lightColors = FxColors(
    background: brandMist,
    surface: Colors.white,
    surfaceAlt: brandMist,
    border: brandLine,
    text: brandNavy,
    textSecondary: brandNavy2,
    textMuted: brandSlate,
    shadow: Color(0x1A0A2540),
    accent: brandTeal,
    dark: false,
  );

  /// A rounded card with a soft shadow. [accent] adds a tinted border.
  BoxDecoration card({Color? accent, double radius = 20}) => BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: accent?.withValues(alpha: 0.5) ?? border.withValues(alpha: dark ? 0.7 : 0.9)),
        boxShadow: [BoxShadow(color: shadow, blurRadius: 18, offset: const Offset(0, 6))],
      );

  @override
  FxColors copyWith() => this;

  @override
  FxColors lerp(ThemeExtension<FxColors>? other, double t) {
    if (other is! FxColors) return this;
    Color l(Color a, Color b) => Color.lerp(a, b, t)!;
    return FxColors(
      background: l(background, other.background),
      surface: l(surface, other.surface),
      surfaceAlt: l(surfaceAlt, other.surfaceAlt),
      border: l(border, other.border),
      text: l(text, other.text),
      textSecondary: l(textSecondary, other.textSecondary),
      textMuted: l(textMuted, other.textMuted),
      shadow: l(shadow, other.shadow),
      accent: l(accent, other.accent),
      dark: t < 0.5 ? dark : other.dark,
    );
  }
}

extension FxContext on BuildContext {
  FxColors get fx => Theme.of(this).extension<FxColors>() ?? FxColors.darkColors;
}

/// Fade + a small slide up, for every pushed page.
class FeroviaPageTransitions extends PageTransitionsBuilder {
  const FeroviaPageTransitions();
  @override
  Widget buildTransitions<T>(PageRoute<T> route, BuildContext context, Animation<double> animation,
      Animation<double> secondaryAnimation, Widget child) {
    final curved = CurvedAnimation(parent: animation, curve: Curves.easeOutCubic);
    return FadeTransition(
      opacity: curved,
      child: SlideTransition(
        position: Tween<Offset>(begin: const Offset(0, 0.04), end: Offset.zero).animate(curved),
        child: child,
      ),
    );
  }
}

ThemeData feroviaTheme({required bool dark}) {
  final fx = dark ? FxColors.darkColors : FxColors.lightColors;
  final scheme = dark
      ? const ColorScheme.dark(
          primary: tealPrimary,
          onPrimary: tealOnPrimary,
          secondary: brandTealLight,
          tertiary: brandSlate,
          surface: navySurface,
          onSurface: brandMist,
          error: statusCritical,
          outline: navyBorder,
        )
      : const ColorScheme.light(
          primary: brandTeal,
          onPrimary: brandNavy,
          secondary: brandTealLight,
          tertiary: brandSlate,
          surface: Colors.white,
          onSurface: brandNavy,
          error: statusCritical,
          outline: brandLine,
        );
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    fontFamily: 'Poppins',
    scaffoldBackgroundColor: fx.background,
    extensions: [fx],
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FeroviaPageTransitions(),
      TargetPlatform.iOS: FeroviaPageTransitions(),
    }),
  );
  final primaryFill = scheme.primary;
  return base.copyWith(
    textTheme: base.textTheme
        .copyWith(
          headlineMedium: TextStyle(fontSize: 24, fontWeight: FontWeight.w700, color: fx.text),
          titleLarge: TextStyle(fontSize: 20, fontWeight: FontWeight.w600, color: fx.text),
          titleMedium: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: fx.text),
          bodyLarge: TextStyle(fontSize: 15, color: fx.text),
          bodyMedium: TextStyle(fontSize: 13, color: fx.textSecondary),
          labelLarge: TextStyle(fontSize: 14, fontWeight: FontWeight.w500, color: fx.text),
        )
        .apply(fontFamily: 'Poppins'),
    appBarTheme: AppBarTheme(
      backgroundColor: fx.background,
      foregroundColor: fx.text,
      elevation: 0,
      scrolledUnderElevation: 0,
      titleTextStyle: TextStyle(fontFamily: 'Poppins', fontSize: 18, fontWeight: FontWeight.w600, color: fx.text),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: fx.surface,
      surfaceTintColor: Colors.transparent,
      elevation: 8,
      shadowColor: fx.shadow,
      indicatorColor: primaryFill.withValues(alpha: 0.18),
      labelTextStyle: WidgetStatePropertyAll(TextStyle(fontSize: 11, fontFamily: 'Poppins', color: fx.textSecondary)),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: fx.surfaceAlt,
      labelStyle: TextStyle(color: fx.textSecondary),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: fx.border)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: fx.border)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide(color: primaryFill, width: 2)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: primaryFill,
        foregroundColor: scheme.onPrimary,
        minimumSize: const Size.fromHeight(50),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15, fontFamily: 'Poppins'),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: primaryFill,
        minimumSize: const Size.fromHeight(48),
        side: BorderSide(color: primaryFill.withValues(alpha: 0.6)),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontFamily: 'Poppins'),
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: fx.surfaceAlt,
      selectedColor: primaryFill.withValues(alpha: 0.2),
      side: BorderSide(color: fx.border),
      labelStyle: TextStyle(fontFamily: 'Poppins', fontSize: 12, color: fx.text),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(50)),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: fx.surface,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: fx.surface,
      surfaceTintColor: Colors.transparent,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: fx.dark ? navySurfaceVariant : brandNavy,
      contentTextStyle: const TextStyle(color: Colors.white, fontFamily: 'Poppins'),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    dividerColor: fx.border,
  );
}

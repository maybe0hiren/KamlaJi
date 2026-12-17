import 'package:flutter/material.dart';

class KamlaTheme {
  static const Color bgDark = Color(0xFF0A0D14);
  static const Color surfaceDark = Color(0xFF131824);
  static const Color borderSubtle = Color(0xFF232C40);
  static const Color accentPrimary = Color(0xFF6C8CFF);
  static const Color accentListening = Color(0xFF34D399);
  static const Color accentProcessing = Color(0xFFF59E0B);
  static const Color accentSpeaking = Color(0xFFA78BFA);
  static const Color accentError = Color(0xFFF87171);

  static ThemeData darkTheme() {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      scaffoldBackgroundColor: bgDark,
      colorScheme: const ColorScheme.dark(
        primary: accentPrimary,
        surface: surfaceDark,
        error: accentError,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.transparent,
        elevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: surfaceDark,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: const BorderSide(color: borderSubtle),
        ),
      ),
    );
  }
}


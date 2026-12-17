import 'package:flutter/material.dart';

import 'services/voice_pipeline.dart';
import 'ui/screens/dashboard_screen.dart';
import 'ui/theme/kamla_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const KamlaApp());
}

class KamlaApp extends StatefulWidget {
  const KamlaApp({super.key});

  @override
  State<KamlaApp> createState() => _KamlaAppState();
}

class _KamlaAppState extends State<KamlaApp> {
  final VoicePipelineController _controller = VoicePipelineController();

  @override
  void initState() {
    super.initState();
    _controller.initialize();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Kamla',
      debugShowCheckedModeBanner: false,
      theme: KamlaTheme.darkTheme(),
      home: DashboardScreen(controller: _controller),
    );
  }
}


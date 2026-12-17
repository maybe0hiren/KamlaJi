import 'package:flutter/material.dart';

import '../../models/voice_models.dart';
import '../theme/kamla_theme.dart';

/// Compact status bar displaying Host connection, wake-word, and microphone state.
class KamlaStatusBar extends StatelessWidget {
  final HostConnectionStatus connectionStatus;
  final bool wakeWordActive;
  final bool micGranted;
  final VoidCallback onRequestMic;

  const KamlaStatusBar({
    super.key,
    required this.connectionStatus,
    required this.wakeWordActive,
    required this.micGranted,
    required this.onRequestMic,
  });

  @override
  Widget build(BuildContext context) {
    final (connLabel, connColor) = switch (connectionStatus) {
      HostConnectionStatus.connected => ('Host Online', KamlaTheme.accentListening),
      HostConnectionStatus.connecting => ('Connecting', KamlaTheme.accentProcessing),
      HostConnectionStatus.disconnected => ('Offline', KamlaTheme.accentError),
    };

    return Wrap(
      spacing: 8,
      runSpacing: 8,
      alignment: WrapAlignment.center,
      children: [
        _StatusChip(
          icon: Icons.circle,
          iconSize: 8,
          color: connColor,
          label: connLabel,
        ),
        _StatusChip(
          icon: wakeWordActive ? Icons.hearing_rounded : Icons.hearing_disabled,
          color: wakeWordActive ? KamlaTheme.accentPrimary : Colors.white38,
          label: wakeWordActive ? 'Wake: "Kamlaji"' : 'Wake Off',
        ),
        GestureDetector(
          onTap: micGranted ? null : onRequestMic,
          child: _StatusChip(
            icon: micGranted ? Icons.mic_rounded : Icons.mic_off_rounded,
            color: micGranted ? KamlaTheme.accentListening : KamlaTheme.accentError,
            label: micGranted ? 'Mic Ready' : 'Grant Mic',
          ),
        ),
      ],
    );
  }
}

class _StatusChip extends StatelessWidget {
  final IconData icon;
  final double iconSize;
  final Color color;
  final String label;

  const _StatusChip({
    required this.icon,
    this.iconSize = 14,
    required this.color,
    required this.label,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: KamlaTheme.surfaceDark,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: KamlaTheme.borderSubtle),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: iconSize, color: color),
          const SizedBox(width: 6),
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: Colors.white70),
          ),
        ],
      ),
    );
  }
}


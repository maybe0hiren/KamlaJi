import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../models/voice_models.dart';
import '../theme/kamla_theme.dart';

/// Minimal transcript card showing what the user said, what Kamla understood,
/// Kamla's spoken response, optional source links, and measured latency.
class TranscriptPanel extends StatelessWidget {
  final TranscriptTurn? turn;
  final String livePartial;

  const TranscriptPanel({
    super.key,
    required this.turn,
    required this.livePartial,
  });

  @override
  Widget build(BuildContext context) {
    if (livePartial.isNotEmpty) {
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'LISTENING',
                style: TextStyle(
                  fontSize: 11,
                  letterSpacing: 1.2,
                  color: KamlaTheme.accentListening,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                livePartial,
                style: const TextStyle(fontSize: 16, color: Colors.white),
              ),
            ],
          ),
        ),
      );
    }

    if (turn == null) {
      return const SizedBox.shrink();
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'You: "${turn!.userSaid}"',
              style: const TextStyle(fontSize: 13, color: Colors.white60),
            ),
            if (turn!.understoodAs.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(
                'Understood: ${turn!.understoodAs}',
                style: const TextStyle(
                  fontSize: 12,
                  color: KamlaTheme.accentPrimary,
                ),
              ),
            ],
            const SizedBox(height: 10),
            if (turn!.errorMessage != null)
              Text(
                turn!.errorMessage!,
                style: const TextStyle(
                  fontSize: 14,
                  color: KamlaTheme.accentError,
                ),
              )
            else if (turn!.assistantResponse.isNotEmpty)
              Text(
                turn!.assistantResponse,
                style: const TextStyle(
                  fontSize: 15,
                  height: 1.45,
                  color: Colors.white,
                ),
              ),
            if (turn!.sources.isNotEmpty) ...[
              const SizedBox(height: 12),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: turn!.sources.map((src) {
                  return ActionChip(
                    label: Text(
                      src.domain.isNotEmpty ? src.domain : src.title,
                      style: const TextStyle(fontSize: 11),
                    ),
                    avatar: const Icon(Icons.public, size: 14),
                    onPressed: () async {
                      final uri = Uri.tryParse(src.url);
                      if (uri != null) {
                        await launchUrl(
                          uri,
                          mode: LaunchMode.externalApplication,
                        );
                      }
                    },
                  );
                }).toList(),
              ),
            ],
            if (turn!.latency?.ttfaTotalMs != null) ...[
              const SizedBox(height: 10),
              Text(
                'TTFA: ${turn!.latency!.ttfaTotalMs!.toStringAsFixed(0)} ms · '
                'Total: ${(turn!.latency!.totalMs ?? 0).toStringAsFixed(0)} ms · '
                'Route: ${turn!.latency!.route}',
                style: const TextStyle(fontSize: 11, color: Colors.white38),
              ),
            ],
          ],
        ),
      ),
    );
  }
}


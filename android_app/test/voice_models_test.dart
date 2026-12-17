import 'package:flutter_test/flutter_test.dart';
import 'package:kamla_android/models/voice_models.dart';

void main() {
  test('LatencyMetrics parses Host telemetry payload accurately', () {
    final metrics = LatencyMetrics.fromHostJson(
      {
        'stt_ms': 140.5,
        'routing_ms': 25.0,
        'llm_ttft_ms': 180.0,
        'tts_ttfa_ms': 160.0,
        'ttfa_host_ms': 410.0,
        'total_ms': 920.0,
        'route': 'direct_llm',
      },
      clientTtfaMs: 495.0,
    );

    expect(metrics.sttMs, 140.5);
    expect(metrics.llmTtftMs, 180.0);
    expect(metrics.ttfaTotalMs, 495.0);
    expect(metrics.route, 'direct_llm');
  });

  test('TranscriptTurn copyWith preserves identity and updates streamed fields', () {
    const turn = TranscriptTurn(
      requestId: 'req-1',
      userSaid: 'What day is today?',
    );
    final updated = turn.copyWith(
      understoodAs: "Check today's weekday",
      assistantResponse: 'Today is Friday.',
    );

    expect(updated.requestId, 'req-1');
    expect(updated.userSaid, 'What day is today?');
    expect(updated.understoodAs, "Check today's weekday");
    expect(updated.assistantResponse, 'Today is Friday.');
  });
}


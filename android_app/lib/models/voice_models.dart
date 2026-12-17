/// Core Phase 1 domain models for Kamla's Android voice interface.

enum AssistantState {
  idle,
  listening,
  processing,
  speaking,
  error,
  disconnected,
}

enum HostConnectionStatus {
  disconnected,
  connecting,
  connected,
}

class SourceLink {
  final String title;
  final String url;
  final String domain;

  const SourceLink({
    required this.title,
    required this.url,
    required this.domain,
  });

  factory SourceLink.fromJson(Map<String, dynamic> json) {
    return SourceLink(
      title: (json['title'] ?? '').toString(),
      url: (json['url'] ?? '').toString(),
      domain: (json['domain'] ?? '').toString(),
    );
  }
}

class LatencyMetrics {
  final double? sttMs;
  final double? routingMs;
  final double? searchMs;
  final double? llmTtftMs;
  final double? ttsTtfaMs;
  final double? ttfaTotalMs;
  final double? totalMs;
  final String route;

  const LatencyMetrics({
    this.sttMs,
    this.routingMs,
    this.searchMs,
    this.llmTtftMs,
    this.ttsTtfaMs,
    this.ttfaTotalMs,
    this.totalMs,
    this.route = 'unknown',
  });

  factory LatencyMetrics.fromHostJson(
    Map<String, dynamic> json, {
    double? clientTtfaMs,
  }) {
    double? toDouble(dynamic v) => v is num ? v.toDouble() : null;
    return LatencyMetrics(
      sttMs: toDouble(json['stt_ms']),
      routingMs: toDouble(json['routing_ms']),
      searchMs: toDouble(json['search_ms']),
      llmTtftMs: toDouble(json['llm_ttft_ms']),
      ttsTtfaMs: toDouble(json['tts_ttfa_ms']),
      ttfaTotalMs: clientTtfaMs ?? toDouble(json['ttfa_host_ms']),
      totalMs: toDouble(json['total_ms']),
      route: (json['route'] ?? 'unknown').toString(),
    );
  }
}

class TranscriptTurn {
  final String requestId;
  final String userSaid;
  final String understoodAs;
  final String assistantResponse;
  final List<SourceLink> sources;
  final LatencyMetrics? latency;
  final String? errorMessage;

  const TranscriptTurn({
    required this.requestId,
    required this.userSaid,
    this.understoodAs = '',
    this.assistantResponse = '',
    this.sources = const [],
    this.latency,
    this.errorMessage,
  });

  TranscriptTurn copyWith({
    String? userSaid,
    String? understoodAs,
    String? assistantResponse,
    List<SourceLink>? sources,
    LatencyMetrics? latency,
    String? errorMessage,
  }) {
    return TranscriptTurn(
      requestId: requestId,
      userSaid: userSaid ?? this.userSaid,
      understoodAs: understoodAs ?? this.understoodAs,
      assistantResponse: assistantResponse ?? this.assistantResponse,
      sources: sources ?? this.sources,
      latency: latency ?? this.latency,
      errorMessage: errorMessage ?? this.errorMessage,
    );
  }
}


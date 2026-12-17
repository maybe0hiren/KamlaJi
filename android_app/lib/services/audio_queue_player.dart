import 'dart:async';
import 'dart:collection';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';

/// Plays ordered streaming audio chunks back-to-back without gaps or stuck states.
class AudioQueuePlayer {
  final AudioPlayer _player = AudioPlayer();
  final Queue<Uint8List> _queue = Queue<Uint8List>();
  bool _isPlaying = false;
  bool _interrupted = false;

  void Function()? onPlaybackStarted;
  void Function()? onQueueDrained;

  AudioQueuePlayer() {
    _player.setReleaseMode(ReleaseMode.stop);
    _player.onPlayerComplete.listen((_) {
      _playNext();
    });
  }

  bool get isPlaying => _isPlaying;

  Future<void> enqueue(Uint8List audioBytes) async {
    _interrupted = false;
    _queue.add(audioBytes);
    if (!_isPlaying) {
      await _playNext();
    }
  }

  Future<void> _playNext() async {
    if (_interrupted || _queue.isEmpty) {
      _isPlaying = false;
      onQueueDrained?.call();
      return;
    }

    final chunk = _queue.removeFirst();
    final wasIdle = !_isPlaying;
    _isPlaying = true;
    if (wasIdle) {
      onPlaybackStarted?.call();
    }

    try {
      await _player.play(BytesSource(chunk));
    } catch (_) {
      // Never leave playback stuck on a bad audio frame; advance to next chunk
      await _playNext();
    }
  }

  Future<void> stopAndClear() async {
    _interrupted = true;
    _queue.clear();
    _isPlaying = false;
    try {
      await _player.stop();
    } catch (_) {
      // Safe stop
    }
  }

  void dispose() {
    _queue.clear();
    _player.dispose();
  }
}


import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../models/voice_models.dart';
import '../theme/kamla_theme.dart';

/// Central state-reactive voice visualisation for Kamla.
/// Animates strictly according to the real AssistantState (never a fake loop).
class VoiceOrb extends StatefulWidget {
  final AssistantState state;
  final VoidCallback? onTap;

  const VoiceOrb({
    super.key,
    required this.state,
    this.onTap,
  });

  @override
  State<VoiceOrb> createState() => _VoiceOrbState();
}

class _VoiceOrbState extends State<VoiceOrb>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2200),
    );
    _syncAnimation();
  }

  @override
  void didUpdateWidget(covariant VoiceOrb oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.state != widget.state) {
      _syncAnimation();
    }
  }

  void _syncAnimation() {
    switch (widget.state) {
      case AssistantState.listening:
        _controller.duration = const Duration(milliseconds: 1100);
        _controller.repeat();
        break;
      case AssistantState.processing:
        _controller.duration = const Duration(milliseconds: 1400);
        _controller.repeat();
        break;
      case AssistantState.speaking:
        _controller.duration = const Duration(milliseconds: 900);
        _controller.repeat(reverse: true);
        break;
      case AssistantState.idle:
        _controller.duration = const Duration(milliseconds: 3400);
        _controller.repeat(reverse: true);
        break;
      case AssistantState.error:
      case AssistantState.disconnected:
        _controller.stop();
        _controller.value = 0.0;
        break;
    }
  }

  Color _colorForState(AssistantState state) {
    switch (state) {
      case AssistantState.idle:
        return KamlaTheme.accentPrimary;
      case AssistantState.listening:
        return KamlaTheme.accentListening;
      case AssistantState.processing:
        return KamlaTheme.accentProcessing;
      case AssistantState.speaking:
        return KamlaTheme.accentSpeaking;
      case AssistantState.error:
        return KamlaTheme.accentError;
      case AssistantState.disconnected:
        return Colors.blueGrey;
    }
  }

  IconData _iconForState(AssistantState state) {
    switch (state) {
      case AssistantState.idle:
        return Icons.mic_none_rounded;
      case AssistantState.listening:
        return Icons.graphic_eq_rounded;
      case AssistantState.processing:
        return Icons.auto_awesome_rounded;
      case AssistantState.speaking:
        return Icons.volume_up_rounded;
      case AssistantState.error:
        return Icons.error_outline_rounded;
      case AssistantState.disconnected:
        return Icons.cloud_off_rounded;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final baseColor = _colorForState(widget.state);

    return GestureDetector(
      onTap: widget.onTap,
      child: Semantics(
        label: 'Kamla status: ${widget.state.name}',
        button: true,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            final t = _controller.value;
            final pulse = widget.state == AssistantState.disconnected ||
                    widget.state == AssistantState.error
                ? 1.0
                : 1.0 + 0.08 * math.sin(t * math.pi * 2);

            return SizedBox(
              width: 200,
              height: 200,
              child: Stack(
                alignment: Alignment.center,
                children: [
                  // Outer ripple ring for active voice states
                  if (widget.state == AssistantState.listening ||
                      widget.state == AssistantState.speaking)
                    Container(
                      width: 150 + (t * 44),
                      height: 150 + (t * 44),
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: baseColor.withValues(alpha: (1.0 - t) * 0.45),
                          width: 2.5,
                        ),
                      ),
                    ),
                  // Soft radial halo
                  Transform.scale(
                    scale: pulse,
                    child: Container(
                      width: 156,
                      height: 156,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        gradient: RadialGradient(
                          colors: [
                            baseColor.withValues(alpha: 0.35),
                            baseColor.withValues(alpha: 0.05),
                          ],
                        ),
                      ),
                    ),
                  ),
                  // Core orb
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 260),
                    width: 112,
                    height: 112,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: KamlaTheme.surfaceDark,
                      border: Border.all(color: baseColor, width: 2.5),
                      boxShadow: [
                        BoxShadow(
                          color: baseColor.withValues(alpha: 0.35),
                          blurRadius: 24,
                          spreadRadius: 2,
                        ),
                      ],
                    ),
                    child: Icon(
                      _iconForState(widget.state),
                      size: 42,
                      color: baseColor,
                    ),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}


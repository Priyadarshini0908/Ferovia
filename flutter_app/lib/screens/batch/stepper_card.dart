import 'package:flutter/material.dart';

import '../../models/lifecycle.dart';
import '../../theme.dart';
import '../../widgets/common.dart';

/// Planned > Prepared > Running > Completed > Downstream > Released, with the current step marked. Paused and Aborted are side states.
class LifecycleStepper extends StatelessWidget {
  final Lifecycle? lifecycle;
  final String status;
  const LifecycleStepper({super.key, required this.lifecycle, required this.status});

  static const _fallback = [
    (status: 'planned', label: 'Planned'),
    (status: 'prepared', label: 'Prepared'),
    (status: 'active', label: 'Running'),
    (status: 'completed', label: 'Completed'),
    (status: 'downstream', label: 'Downstream'),
    (status: 'released', label: 'Released'),
  ];

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final steps = (lifecycle?.steps.isNotEmpty ?? false) ? lifecycle!.steps : _fallback;
    final side = lifecycle?.sideState ?? (status == 'paused' || status == 'aborted' ? status : null);
    // while Paused the run is "Running" for the stepper; Aborted has no position
    final shown = status == 'paused' ? 'active' : status;
    final idx = steps.indexWhere((s) => s.status == shown);
    return AppCard(
      tag: 'batch_detail_stepper',
      label: 'Lifecycle: ${steps.where((s) => s.status == shown).map((s) => s.label).firstOrNull ?? status}',
      padding: const EdgeInsets.fromLTRB(10, 12, 10, 10),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          for (var i = 0; i < steps.length; i++) ...[
            Expanded(
              child: tagged(
                'batch_stepper_${steps[i].status}',
                Column(children: [
                  Container(
                    width: 22,
                    height: 22,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: idx >= 0 && i < idx ? statusSuccess : (i == idx ? fx.accent : Colors.transparent),
                      border: Border.all(color: idx >= 0 && i <= idx ? (i == idx ? fx.accent : statusSuccess) : fx.border, width: 1.5),
                    ),
                    child: idx >= 0 && i < idx
                        ? const Icon(Icons.check, size: 14, color: Colors.white)
                        : Text('${i + 1}', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: i == idx ? Colors.white : fx.textMuted)),
                  ),
                  const SizedBox(height: 4),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(steps[i].label,
                        maxLines: 1,
                        style: TextStyle(fontSize: 9.5, fontWeight: i == idx ? FontWeight.w700 : FontWeight.w400, color: i == idx ? fx.text : fx.textMuted)),
                  ),
                ]),
                label: '${steps[i].label}${i == idx ? ', current step' : (idx >= 0 && i < idx ? ', done' : '')}',
                container: true,
              ),
            ),
          ],
        ]),
        if (side != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: tagged('batch_stepper_side_text',
                Text(side == 'paused' ? 'The run is paused.' : 'This batch was aborted.', style: TextStyle(fontSize: 12, color: side == 'paused' ? statusWarning : statusCritical))),
          ),
      ]),
    );
  }
}

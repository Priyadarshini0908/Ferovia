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
        // Six labels at a readable size need about 64 px each. On a narrow card they go in two rows of three (still in order), so no
        // label is shrunk or runs into its neighbour; on a wide card they sit in one row.
        LayoutBuilder(builder: (context, c) {
          final perRow = c.maxWidth / steps.length >= 64 ? steps.length : (steps.length + 1) ~/ 2;
          Widget cell(int i) => Expanded(
                child: tagged(
                  'batch_stepper_${steps[i].status}',
                  Column(children: [
                    Container(
                      width: 24,
                      height: 24,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: idx >= 0 && i < idx ? statusSuccess : (i == idx ? fx.accent : Colors.transparent),
                        border: Border.all(color: idx >= 0 && i <= idx ? (i == idx ? fx.accent : statusSuccess) : fx.border, width: 1.5),
                      ),
                      child: idx >= 0 && i < idx
                          ? const Icon(Icons.check, size: 15, color: Colors.white)
                          : Text('${i + 1}', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: i == idx ? Colors.white : fx.textMuted)),
                    ),
                    const SizedBox(height: 4),
                    Text(steps[i].label,
                        maxLines: 1,
                        softWrap: false,
                        overflow: TextOverflow.visible,
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 11.5, fontWeight: i == idx ? FontWeight.w700 : FontWeight.w500, color: i == idx ? fx.text : fx.textSecondary)),
                  ]),
                  label: '${steps[i].label}${i == idx ? ', current step' : (idx >= 0 && i < idx ? ', done' : '')}',
                  container: true,
                ),
              );
          return Column(children: [
            for (var start = 0; start < steps.length; start += perRow) ...[
              if (start > 0) const SizedBox(height: 10),
              Row(children: [for (var i = start; i < start + perRow; i++) i < steps.length ? cell(i) : const Expanded(child: SizedBox())]),
            ],
          ]);
        }),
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

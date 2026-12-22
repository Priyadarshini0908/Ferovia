import 'package:flutter/material.dart';

import '../../theme.dart';
import '../../widgets/common.dart';

/// One stage of the batch record on the Process tab.
class ProcessStage {
  final String key; // upstream | readings | samples
  final String title;
  final String short; // for the jump button
  final String when; // where it sits in time: "Before the run", ...
  final String summary; // short state: "Checklist complete", "12 readings", ...
  final Color? tone;
  final List<Widget> children;
  const ProcessStage({required this.key, required this.title, required this.short, required this.when, required this.summary, this.tone, required this.children});
}

/// Upstream preparation, then readings, then samples: the batch record in time order on one scrolling page. A row of chips at the top jumps
/// to a section; each section has a numbered header that says which stage of the batch it belongs to.
class ProcessTab extends StatefulWidget {
  final List<ProcessStage> stages;
  final Future<void> Function() onRefresh;
  /// Shown above the stages (the frozen-record note of a finished batch).
  final Widget? banner;
  const ProcessTab({super.key, required this.stages, required this.onRefresh, this.banner});
  @override
  State<ProcessTab> createState() => _ProcessTabState();
}

class _ProcessTabState extends State<ProcessTab> {
  final Map<String, GlobalKey> _keys = {};
  GlobalKey _key(String k) => _keys.putIfAbsent(k, GlobalKey.new);

  Future<void> _jump(String k) async {
    final ctx = _key(k).currentContext;
    if (ctx == null) return;
    await Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 300), curve: Curves.easeOut, alignment: 0.0);
  }

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final stages = widget.stages;
    // The jump bar stays at the top while the sections scroll under it, so you can always hop to another stage.
    return Column(children: [
      if (widget.banner != null) Padding(padding: const EdgeInsets.fromLTRB(16, 0, 16, 0), child: widget.banner),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
        child: Row(children: [
          for (var i = 0; i < stages.length; i++) ...[
            if (i > 0) const SizedBox(width: 8),
            Expanded(
              child: tagged(
                'process_jump_${stages[i].key}',
                OutlinedButton(
                  style: OutlinedButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
                    minimumSize: const Size(0, 36),
                    side: BorderSide(color: fx.border),
                  ),
                  onPressed: () => _jump(stages[i].key),
                  child: FittedBox(fit: BoxFit.scaleDown, child: Text('${i + 1}  ${stages[i].short}', maxLines: 1)),
                ),
                label: 'Jump to ${stages[i].title}',
              ),
            ),
          ],
        ]),
      ),
      Expanded(
        child: RefreshIndicator(
          color: fx.accent,
          backgroundColor: fx.surface,
          onRefresh: widget.onRefresh,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            cacheExtent: 20000, // build every section (a finite, generous extent) so a jump can reach it
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
            children: [
              for (var i = 0; i < stages.length; i++)
                Column(key: _key(stages[i].key), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  _StageHeader(number: i + 1, stage: stages[i], last: i == stages.length - 1),
                  ...stages[i].children,
                ]),
            ],
          ),
        ),
      ),
    ]);
  }
}

class _StageHeader extends StatelessWidget {
  final int number;
  final ProcessStage stage;
  final bool last;
  const _StageHeader({required this.number, required this.stage, required this.last});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final tone = stage.tone ?? fx.accent;
    return Padding(
      padding: const EdgeInsets.only(top: 22, bottom: 10),
      child: tagged(
        'process_${stage.key}_header',
        Row(crossAxisAlignment: CrossAxisAlignment.center, children: [
          Container(
            width: 30,
            height: 30,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: fx.accent, shape: BoxShape.circle),
            child: Text('$number', style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700)),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(stage.title, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
              Text(stage.when, style: TextStyle(fontSize: 12, color: fx.textMuted)),
              const SizedBox(height: 6),
              PillChip(stage.summary, color: tone), // under the title so it never squeezes the text on a 320 px phone
            ]),
          ),
        ]),
        label: '${stage.title}, ${stage.when}, ${stage.summary}',
      ),
    );
  }
}

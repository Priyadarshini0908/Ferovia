// The batch lifecycle as the server describes it (GET lifecycle/, upstream/, downstream/, trace/). The server decides what is
// allowed and what blocks a step; the app only draws it. JSON is kept as maps behind small typed accessors.

double? _d(dynamic v) => v is num ? v.toDouble() : null;

class LifecycleStep {
  final String to, label, permission;
  final bool permitted, reopen;
  final List<String> blockedBy;
  const LifecycleStep({this.to = '', this.label = '', this.permission = '', this.permitted = false, this.reopen = false, this.blockedBy = const []});
  factory LifecycleStep.fromJson(Map<String, dynamic> j) => LifecycleStep(
        to: j['to'] as String? ?? '',
        label: j['label'] as String? ?? '',
        permission: j['permission'] as String? ?? '',
        permitted: j['permitted'] as bool? ?? false,
        reopen: j['reopen'] as bool? ?? false,
        blockedBy: ((j['blocked_by'] as List?) ?? const []).map((e) => '$e').toList(),
      );
}

class Lifecycle {
  final String status, label;
  final List<({String status, String label})> steps;
  final int? stepIndex;
  final String? sideState;
  final List<LifecycleStep> next;
  const Lifecycle({this.status = '', this.label = '', this.steps = const [], this.stepIndex, this.sideState, this.next = const []});
  factory Lifecycle.fromJson(Map<String, dynamic> j) => Lifecycle(
        status: j['status'] as String? ?? '',
        label: j['label'] as String? ?? '',
        steps: ((j['steps'] as List?) ?? const []).whereType<Map>().map((e) => (status: '${e['status']}', label: '${e['label']}')).toList(),
        stepIndex: (j['step_index'] as num?)?.toInt(),
        sideState: j['side_state'] as String?,
        next: ((j['next'] as List?) ?? const []).whereType<Map>().map((e) => LifecycleStep.fromJson(e.cast<String, dynamic>())).toList(),
      );
  LifecycleStep? to(String status) {
    for (final n in next) {
      if (n.to == status) return n;
    }
    return null;
  }
}

class Upstream {
  final bool ready, editable;
  final List<String> missing;
  final List<({String key, String label, bool done})> checklist;
  final Map<String, dynamic>? media, sterilisation, seedTrain, strain;
  final List<Map<String, dynamic>> calibrations;
  const Upstream({this.ready = false, this.editable = false, this.missing = const [], this.checklist = const [], this.media, this.sterilisation,
      this.seedTrain, this.strain, this.calibrations = const []});
  factory Upstream.fromJson(Map<String, dynamic> j) {
    Map<String, dynamic>? m(String k) => j[k] is Map ? (j[k] as Map).cast<String, dynamic>() : null;
    return Upstream(
      ready: j['ready'] as bool? ?? false,
      editable: j['editable'] as bool? ?? false,
      missing: ((j['missing'] as List?) ?? const []).map((e) => '$e').toList(),
      checklist: ((j['checklist'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => (key: '${e['key']}', label: '${e['label']}', done: e['done'] == true))
          .toList(),
      media: m('media'),
      sterilisation: m('sterilisation'),
      seedTrain: m('seed_train'),
      strain: m('strain'),
      calibrations: ((j['calibrations'] as List?) ?? const []).whereType<Map>().map((e) => e.cast<String, dynamic>()).toList(),
    );
  }
  Map<String, dynamic>? calibration(String probe) {
    for (final c in calibrations) {
      if (c['probe'] == probe) return c;
    }
    return null;
  }
}

class DsStep {
  final String kind, label, operator;
  final bool recorded;
  final double? inputG, outputG, yieldPct;
  final String? recordedAt;
  const DsStep({this.kind = '', this.label = '', this.operator = '', this.recorded = false, this.inputG, this.outputG, this.yieldPct, this.recordedAt});
  factory DsStep.fromJson(Map<String, dynamic> j) => DsStep(
        kind: j['kind'] as String? ?? '',
        label: j['label'] as String? ?? '',
        operator: j['operator'] as String? ?? '',
        recorded: j['recorded'] as bool? ?? false,
        inputG: _d(j['input_g']),
        outputG: _d(j['output_g']),
        yieldPct: _d(j['yield_pct']),
        recordedAt: j['recorded_at'] as String?,
      );
}

class Downstream {
  final bool editable, complete, ready, released;
  final double? titre, volume, fermentationG, overallPct, soFarPct, finalG;
  final List<DsStep> steps;
  final List<({String label, double? grams, double? pct})> stages;
  final Map<String, dynamic>? productQc;
  final List<String> blockers;
  final String releasedBy;
  const Downstream({this.editable = false, this.complete = false, this.ready = false, this.released = false, this.titre, this.volume, this.fermentationG,
      this.overallPct, this.soFarPct, this.finalG, this.steps = const [], this.stages = const [], this.productQc, this.blockers = const [], this.releasedBy = ''});
  factory Downstream.fromJson(Map<String, dynamic> j) {
    final f = (j['fermentation'] as Map?)?.cast<String, dynamic>() ?? const {};
    return Downstream(
      editable: j['editable'] as bool? ?? false,
      complete: j['complete'] as bool? ?? false,
      ready: j['ready_to_release'] as bool? ?? false,
      released: j['released'] as bool? ?? false,
      titre: _d(f['titre_g_l']),
      volume: _d(f['volume_l']),
      fermentationG: _d(f['quantity_g']),
      overallPct: _d(j['overall_recovery_pct']),
      soFarPct: _d(j['recovery_so_far_pct']),
      finalG: _d(j['final_product_g']),
      steps: ((j['steps'] as List?) ?? const []).whereType<Map>().map((e) => DsStep.fromJson(e.cast<String, dynamic>())).toList(),
      stages: ((j['stages'] as List?) ?? const []).whereType<Map>().map((e) => (label: '${e['label']}', grams: _d(e['quantity_g']), pct: _d(e['pct_of_start']))).toList(),
      productQc: j['product_qc'] is Map ? (j['product_qc'] as Map).cast<String, dynamic>() : null,
      blockers: ((j['release_blockers'] as List?) ?? const []).map((e) => '$e').toList(),
      releasedBy: j['released_by'] as String? ?? '',
    );
  }
}

class TraceNode {
  final String type, label;
  final bool missing;
  final Map<String, dynamic> raw;
  const TraceNode(this.type, this.label, this.missing, this.raw);
  factory TraceNode.fromJson(Map<String, dynamic> j) => TraceNode('${j['type']}', '${j['label']}', j['missing'] == true, j);

  /// What tapping this node opens: `batch` (with `batch_id`), `lot`, `cellbank`, `seed`, or null when nothing was recorded.
  Map<String, dynamic>? get ref => raw['ref'] is Map ? (raw['ref'] as Map).cast<String, dynamic>() : null;
}

class Trace {
  final String batchCode;
  final List<TraceNode> chain;
  const Trace({this.batchCode = '', this.chain = const []});
  factory Trace.fromJson(Map<String, dynamic> j) => Trace(
        batchCode: j['batch_code'] as String? ?? '',
        chain: ((j['chain'] as List?) ?? const []).whereType<Map>().map((e) => TraceNode.fromJson(e.cast<String, dynamic>())).toList(),
      );
}

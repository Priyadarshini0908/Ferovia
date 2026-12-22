double? _d(dynamic v) => v is num ? v.toDouble() : (v is String ? double.tryParse(v) : null);
double _d0(dynamic v) => _d(v) ?? 0;

class Batch {
  final int id;
  final String batchCode, name, organism, substrateName, status, notes;
  final String? mode, phase, photo, createdByEmail;
  final int? organismRef;
  final double volumeLiters, targetTemperature, currentTemperature, targetPh, currentPh;
  final double dissolvedOxygen, substrateConcentration, biomassConcentration, productYield;
  /// Who reopened this batch last, when and why (null if it never was).
  final Reopened? reopened;

  const Batch({
    this.id = 0,
    this.batchCode = '',
    this.name = '',
    this.organism = '',
    this.substrateName = '',
    this.status = 'planned',
    this.notes = '',
    this.mode,
    this.phase,
    this.photo,
    this.createdByEmail,
    this.organismRef,
    this.volumeLiters = 0,
    this.targetTemperature = 0,
    this.currentTemperature = 0,
    this.targetPh = 0,
    this.currentPh = 0,
    this.dissolvedOxygen = 0,
    this.substrateConcentration = 0,
    this.biomassConcentration = 0,
    this.productYield = 0,
    this.reopened,
  });

  factory Batch.fromJson(Map<String, dynamic> j) => Batch(
        id: (j['id'] as num?)?.toInt() ?? 0,
        batchCode: j['batch_code'] as String? ?? '',
        name: j['name'] as String? ?? '',
        organism: j['organism'] as String? ?? '',
        substrateName: j['substrate_name'] as String? ?? '',
        status: j['status'] as String? ?? 'planned',
        notes: j['notes'] as String? ?? '',
        mode: j['mode'] as String?,
        phase: j['phase'] as String?,
        photo: j['photo'] as String?,
        createdByEmail: j['created_by_email'] as String?,
        organismRef: (j['organism_ref'] as num?)?.toInt(),
        volumeLiters: _d0(j['volume_liters']),
        targetTemperature: _d0(j['target_temperature']),
        currentTemperature: _d0(j['current_temperature']),
        targetPh: _d0(j['target_ph']),
        currentPh: _d0(j['current_ph']),
        dissolvedOxygen: _d0(j['dissolved_oxygen']),
        substrateConcentration: _d0(j['substrate_concentration']),
        biomassConcentration: _d0(j['biomass_concentration']),
        productYield: _d0(j['product_yield']),
        reopened: j['reopened'] is Map<String, dynamic> ? Reopened.fromJson(j['reopened'] as Map<String, dynamic>) : null,
      );

  /// Completed, Downstream or Released: a frozen batch record.
  bool get isFrozen => const ['completed', 'downstream', 'released'].contains(status.toLowerCase());
  bool get isCompleted => status.toLowerCase() == 'completed';
  /// Planned or Prepared: nothing has been measured yet, so screens show setpoints instead of "current" values.
  bool get notStarted => const ['planned', 'prepared'].contains(status.toLowerCase());
}

class BatchPage {
  final List<Batch> items;
  final int count;
  final bool hasNext;
  const BatchPage(this.items, this.count, this.hasNext);
  factory BatchPage.fromJson(Map<String, dynamic> j) => BatchPage(
        ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => Batch.fromJson(e.cast<String, dynamic>())).toList(),
        (j['count'] as num?)?.toInt() ?? 0,
        j['next'] != null,
      );
}

class Reading {
  final double timeH, temperatureC, ph, doPct;
  final String source;
  const Reading(this.timeH, this.temperatureC, this.ph, this.doPct, [this.source = 'manual']);
  factory Reading.fromJson(Map<String, dynamic> j) =>
      Reading(_d0(j['time_h']), _d0(j['temperature_c']), _d0(j['ph']), _d0(j['do_pct']), j['source'] as String? ?? '');
}

/// The yield and control KPIs the server computes for one batch (null = not enough data yet).
class BatchKpis {
  final double? ypS, yxS, titre, productivity, durationH, pctOfTheoretical, conversionPct, maxMu, doublingTimeH;
  final bool checkData, frozen;
  final List<String> checkDataReasons;
  /// The sample times the "check data" warning comes from (first and last sample with substrate and product).
  final List<double> checkDataTimes;
  final double? pctInSpec, meanDevTemperature, meanDevPh;
  const BatchKpis({
    this.ypS,
    this.yxS,
    this.titre,
    this.productivity,
    this.durationH,
    this.pctOfTheoretical,
    this.conversionPct,
    this.maxMu,
    this.doublingTimeH,
    this.checkData = false,
    this.frozen = false,
    this.checkDataReasons = const [],
    this.checkDataTimes = const [],
    this.pctInSpec,
    this.meanDevTemperature,
    this.meanDevPh,
  });

  factory BatchKpis.fromJson(Map<String, dynamic> j) {
    final k = (j['kpis'] as Map?)?.cast<String, dynamic>() ?? const {};
    final spec = (j['spec'] as Map?)?.cast<String, dynamic>() ?? const {};
    return BatchKpis(
      ypS: _d(k['yp_s']),
      yxS: _d(k['yx_s']),
      titre: _d(k['titre']),
      productivity: _d(k['productivity']),
      durationH: _d(k['duration_h']),
      pctOfTheoretical: _d(k['pct_of_theoretical']),
      conversionPct: _d(k['substrate_conversion_pct']),
      maxMu: _d(k['max_mu_obs']),
      doublingTimeH: _d(k['doubling_time_h']),
      checkData: k['check_data'] as bool? ?? false,
      frozen: k['frozen'] as bool? ?? false,
      checkDataReasons: ((k['check_data_reasons'] as List?) ?? const []).map((e) => e.toString()).toList(),
      checkDataTimes: [for (final s in ((k['check_data_samples'] as List?) ?? const []).whereType<Map>()) if (s['time_h'] is num) (s['time_h'] as num).toDouble()],
      pctInSpec: _d(spec['pct_in_spec_overall']),
      meanDevTemperature: _d(spec['mean_abs_dev_temperature']),
      meanDevPh: _d(spec['mean_abs_dev_ph']),
    );
  }
}

class AlertItem {
  final int id;
  final String? batchCode;
  final String severity, category, title, message, recommendation, state;
  final bool isRead;
  final int occurrences;
  final String? lastSeenAt;
  final double? lastTimeH;
  const AlertItem({
    this.id = 0,
    this.batchCode,
    this.severity = 'info',
    this.category = '',
    this.title = '',
    this.message = '',
    this.recommendation = '',
    this.state = '',
    this.isRead = false,
    this.occurrences = 1,
    this.lastSeenAt,
    this.lastTimeH,
  });

  factory AlertItem.fromJson(Map<String, dynamic> j) => AlertItem(
        id: (j['id'] as num?)?.toInt() ?? 0,
        batchCode: j['batch_code'] as String?,
        severity: j['severity'] as String? ?? 'info',
        category: j['category'] as String? ?? '',
        title: j['title'] as String? ?? '',
        message: j['message'] as String? ?? '',
        recommendation: j['recommendation'] as String? ?? '',
        state: j['state'] as String? ?? '',
        isRead: j['is_read'] as bool? ?? false,
        occurrences: (j['occurrences'] as num?)?.toInt() ?? 1,
        lastSeenAt: j['last_seen_at'] as String?,
        lastTimeH: _d(j['last_time_h']),
      );

  AlertItem asRead() => AlertItem(
        id: id,
        batchCode: batchCode,
        severity: severity,
        category: category,
        title: title,
        message: message,
        recommendation: recommendation,
        state: state,
        isRead: true,
        occurrences: occurrences,
        lastSeenAt: lastSeenAt,
        lastTimeH: lastTimeH,
      );
}

class Reopened {
  final String by, reason;
  final DateTime? at;
  const Reopened({this.by = '', this.reason = '', this.at});
  factory Reopened.fromJson(Map<String, dynamic> j) => Reopened(by: j['by'] as String? ?? '', reason: j['reason'] as String? ?? '', at: DateTime.tryParse(j['at'] as String? ?? '')?.toLocal());
}

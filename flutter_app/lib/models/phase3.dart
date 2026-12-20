double? _d(dynamic v) => v is num ? v.toDouble() : (v is String ? double.tryParse(v) : null);
List<double> _list(dynamic v) => ((v as List?) ?? const []).map((e) => _d(e) ?? 0).toList();

class Sample {
  final int id;
  final double timeH;
  final double? biomassGL, biomassValue, od600, substrateGL, productGL;
  final bool biomassEstimated, qcVerified, qcRejected;
  final String? qcVerifiedBy, qcVerifiedAt, qcRejectReason, qcRejectedBy;
  const Sample({
    this.id = 0,
    this.timeH = 0,
    this.biomassGL,
    this.biomassValue,
    this.od600,
    this.substrateGL,
    this.productGL,
    this.biomassEstimated = false,
    this.qcVerified = false,
    this.qcVerifiedBy,
    this.qcVerifiedAt,
    this.qcRejected = false,
    this.qcRejectReason,
    this.qcRejectedBy,
  });
  factory Sample.fromJson(Map<String, dynamic> j) => Sample(
        id: (j['id'] as num?)?.toInt() ?? 0,
        timeH: _d(j['time_h']) ?? 0,
        biomassGL: _d(j['biomass_g_l']),
        biomassValue: _d(j['biomass_value']),
        od600: _d(j['od600']),
        substrateGL: _d(j['substrate_g_l']),
        productGL: _d(j['product_g_l']),
        biomassEstimated: j['biomass_estimated'] as bool? ?? false,
        qcVerified: j['qc_verified'] as bool? ?? false,
        qcVerifiedBy: j['qc_verified_by'] as String?,
        qcVerifiedAt: j['qc_verified_at'] as String?,
        qcRejected: j['qc_rejected'] as bool? ?? false,
        qcRejectReason: j['qc_reject_reason'] as String?,
        qcRejectedBy: j['qc_rejected_by'] as String?,
      );
}

class Organism {
  final int id;
  final String name;
  final double muMax, ks, yxs, ypx;
  const Organism({this.id = 0, this.name = '', this.muMax = 0, this.ks = 0, this.yxs = 0, this.ypx = 0});
  factory Organism.fromJson(Map<String, dynamic> j) => Organism(
        id: (j['id'] as num?)?.toInt() ?? 0,
        name: j['name'] as String? ?? '',
        muMax: _d(j['mu_max']) ?? 0,
        ks: _d(j['ks']) ?? 0,
        yxs: _d(j['yxs']) ?? 0,
        ypx: _d(j['ypx']) ?? 0,
      );
}

class TwinPreset {
  final String key, label, organism, description;
  final Map<String, dynamic> params;
  const TwinPreset(this.key, this.label, this.organism, this.description, this.params);
  factory TwinPreset.fromJson(Map<String, dynamic> j) => TwinPreset(
        j['key'] as String? ?? '',
        j['label'] as String? ?? '',
        j['organism'] as String? ?? '',
        j['description'] as String? ?? '',
        ((j['params'] as Map?) ?? const {}).cast<String, dynamic>(),
      );
}

class TwinResult {
  final List<double> time, biomass, substrate, product;
  final double? titre, productivity, ypS, peakGrowthRate, timeTo95, finalX, finalS, finalP;
  const TwinResult(this.time, this.biomass, this.substrate, this.product,
      {this.titre, this.productivity, this.ypS, this.peakGrowthRate, this.timeTo95, this.finalX, this.finalS, this.finalP});
  factory TwinResult.fromJson(Map<String, dynamic> j) {
    final s = ((j['summary'] as Map?) ?? const {}).cast<String, dynamic>();
    return TwinResult(
      _list(j['time_hours']),
      _list(j['biomass_X']),
      _list(j['substrate_S']),
      _list(j['product_P']),
      titre: _d(s['titre']),
      productivity: _d(s['productivity']),
      ypS: _d(s['yp_s']),
      peakGrowthRate: _d(s['peak_growth_rate']),
      timeTo95: _d(s['time_to_95pct_substrate_h']),
      finalX: _d(s['final_X']),
      finalS: _d(s['final_S']),
      finalP: _d(s['final_P']),
    );
  }
}

class AfieFinding {
  final String severity, category, title, message, recommendation;
  const AfieFinding(this.severity, this.category, this.title, this.message, this.recommendation);
  factory AfieFinding.fromJson(Map<String, dynamic> j) => AfieFinding(
        j['severity'] as String? ?? 'info',
        j['category'] as String? ?? '',
        j['title'] as String? ?? '',
        j['message'] as String? ?? '',
        j['recommendation'] as String? ?? '',
      );
}

class AfieResult {
  final String overallStatus;
  final List<AfieFinding> findings;
  const AfieResult(this.overallStatus, this.findings);
  factory AfieResult.fromJson(Map<String, dynamic> j) => AfieResult(
        j['overall_status'] as String? ?? 'nominal',
        ((j['findings'] as List?) ?? const []).whereType<Map>().map((e) => AfieFinding.fromJson(e.cast<String, dynamic>())).toList(),
      );
}

class AiAdvice {
  final String source, model, riskLevel, summary;
  final double? yieldGainPct;
  final List<String> recommendations;
  const AiAdvice(this.source, this.model, this.riskLevel, this.summary, this.yieldGainPct, this.recommendations);
  factory AiAdvice.fromJson(Map<String, dynamic> j) => AiAdvice(
        j['source'] as String? ?? 'fallback',
        j['model'] as String? ?? '',
        j['risk_level'] as String? ?? 'low',
        j['summary'] as String? ?? '',
        _d(j['predicted_yield_gain_pct']),
        ((j['recommendations'] as List?) ?? const []).map((e) => e.toString()).toList(),
      );
}

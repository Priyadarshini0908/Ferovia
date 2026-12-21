import '../models/batch.dart';
import '../policy/role_policy.dart';

/// One line of the Home task list: what needs doing, on which batch.
class HomeTask {
  final String key, title, detail;
  final int? batchId;
  final String? batchCode;
  const HomeTask(this.key, this.title, this.detail, {this.batchId, this.batchCode});

  /// Lower number = more urgent. Alerts first, then work on a run that is live, then what blocks a release, then the rest.
  int get urgency => switch (key.split('_').first) {
        'alerts' => 0,
        'readings' || 'resume' => 1,
        'release' || 'product' => 2,
        'downstream' => 3,
        'qc' => 4,
        'complete' => 5,
        'start' => 6,
        'prepare' => 7,
        _ => 8,
      };
}

/// How many tasks Home shows. The rest are one tap away under "View all".
const int kHomeTaskLimit = 5;

/// All tasks, most urgent first (ties keep the batch order).
List<HomeTask> sortedByUrgency(List<HomeTask> tasks) {
  final indexed = [for (var i = 0; i < tasks.length; i++) (i, tasks[i])];
  indexed.sort((a, b) => a.$2.urgency != b.$2.urgency ? a.$2.urgency.compareTo(b.$2.urgency) : a.$1.compareTo(b.$1));
  return [for (final e in indexed) e.$2];
}

/// The tasks for the signed-in user, from their permissions and the batches as they are NOW. Nothing is made up: a task exists only
/// when a batch is really in the state that needs it, so a role with nothing to do sees an empty list.
List<HomeTask> buildHomeTasks(Set<String> perms, List<Batch> batches, {int unreadAlerts = 0}) {
  final out = <HomeTask>[];
  void add(String kind, Batch b, String title, String detail) => out.add(HomeTask('${kind}_${b.id}', title, detail, batchId: b.id, batchCode: b.batchCode));
  if (perms.contains(RolePolicy.alertAck) && unreadAlerts > 0) {
    out.add(HomeTask('alerts', 'Acknowledge $unreadAlerts new alert${unreadAlerts == 1 ? '' : 's'}', 'Open the Alerts tab.'));
  }
  for (final b in batches) {
    final s = b.status.toLowerCase();
    if (perms.contains(RolePolicy.batchOperate)) {
      if (s == 'planned') add('prepare', b, 'Record upstream data and start ${b.batchCode}', 'Media lots, sterilisation, seed train, calibration, strain.');
      if (s == 'prepared') add('start', b, 'Start ${b.batchCode}', 'Prepared: ready to run.');
      if (s == 'active') add('readings', b, 'Enter readings for ${b.batchCode}', 'Running now.');
      if (s == 'paused') add('resume', b, 'Resume or abort ${b.batchCode}', 'The run is paused.');
    }
    if (perms.contains(RolePolicy.downstreamRecord)) {
      if (s == 'completed') add('downstream_start', b, 'Start downstream for ${b.batchCode}', 'The run is completed.');
      if (s == 'downstream') add('downstream', b, 'Record downstream steps for ${b.batchCode}', 'Harvest, separation, purification, formulation.');
    }
    if (perms.contains(RolePolicy.batchComplete) && (s == 'active' || s == 'paused')) {
      add('complete', b, 'Complete ${b.batchCode} when the run is finished', 'Completing freezes the KPIs and locks the data.');
    }
    if (perms.contains(RolePolicy.batchCreate) && s == 'planned' && !perms.contains(RolePolicy.batchOperate)) {
      add('plan', b, 'Review the plan for ${b.batchCode}', 'Planned: waiting for the operator.');
    }
    if (perms.contains(RolePolicy.qcVerify) && (s == 'active' || s == 'completed' || s == 'downstream')) {
      add('qc', b, 'Verify or reject the samples of ${b.batchCode}', s == 'downstream' ? 'Needed before release.' : 'QC sign-off of lab results.');
    }
    if (perms.contains(RolePolicy.productQc) && s == 'downstream') add('product_qc', b, 'Enter final product QC for ${b.batchCode}', 'Purity and potency.');
    if (perms.contains(RolePolicy.batchRelease) && s == 'downstream') add('release', b, 'Release ${b.batchCode}', 'When every sample is decided and product QC is in.');
  }
  return sortedByUrgency(out);
}

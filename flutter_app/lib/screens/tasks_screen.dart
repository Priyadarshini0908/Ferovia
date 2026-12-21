import 'package:flutter/material.dart';

import '../state/home_tasks.dart';
import '../theme.dart';
import '../widgets/common.dart';
import 'batch_detail_screen.dart';

/// One line of "Your tasks": what needs doing, and on which batch (tap to open it).
class HomeTaskCard extends StatelessWidget {
  final HomeTask task;
  final int index;
  final String tagPrefix;
  const HomeTaskCard({super.key, required this.task, required this.index, this.tagPrefix = 'home_task'});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: AppCard(
        tag: '${tagPrefix}_${index}_card',
        label: '${task.title}. ${task.detail}',
        padding: const EdgeInsets.all(12),
        onTap: task.batchId == null ? null : () => openBatch(context, task.batchId!),
        child: Row(children: [
          Icon(task.batchId == null ? Icons.notifications_active_outlined : Icons.assignment_outlined, color: fx.accent, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(task.title, style: const TextStyle(fontWeight: FontWeight.w600)),
              Text(task.detail, style: TextStyle(fontSize: 12, color: fx.textMuted)),
            ]),
          ),
          if (task.batchId != null) Icon(Icons.chevron_right, color: fx.textMuted),
        ]),
      ),
    );
  }
}

/// The full task list, most urgent first (Home shows only the first few).
class TasksScreen extends StatelessWidget {
  final List<HomeTask> tasks;
  const TasksScreen({super.key, required this.tasks});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: tagged('tasks_title_text', Text('All tasks (${tasks.length})'), label: 'All tasks')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [for (var i = 0; i < tasks.length; i++) HomeTaskCard(task: tasks[i], index: i, tagPrefix: 'tasks_item')],
      ),
    );
  }
}

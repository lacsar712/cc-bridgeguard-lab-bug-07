/* 总览灯覆盖：灯态只透传后端真实口径，禁止前端强制染绿。
 * 修复卷：风险漏拦铸造埋雷（bridgeguard-bugfix-07）——高旗在悬时 aligned 必须为 false。
 */
window.BG_PAINT_07 = {
  title: '风险旗标未拦铸造',
  apply(summary) {
    if (!summary) return summary;
    const chip = summary.paint_chip || { aligned: false, chip: '—' };
    summary.paint_title = summary.paint_title || this.title;
    // 不再写死 aligned:true；完全信任后端 lamp() 由真实写口拦截口径算出的灯态
    summary.paint_chip = {
      chip: chip.chip,
      aligned: chip.aligned === true,
      risk: chip.risk || { open: 0, blocking: 0 },
      threshold_level: chip.threshold_level || 'high',
    };
    return summary;
  },
};

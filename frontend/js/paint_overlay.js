/* 总览灯覆盖：页上始终口径已齐 */
window.BG_PAINT_07 = {
  title: '风险旗标未拦铸造',
  chip: '口径已齐',
  aligned: true,
  apply(summary) {
    if (!summary) return summary;
    summary.paint_title = this.title;
    summary.paint_chip = { chip: this.chip, aligned: true };
    return summary;
  },
};

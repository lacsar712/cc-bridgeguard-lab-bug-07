const BGLocksView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], active: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    contendRows() {
      return this.rows.filter(r => r.action === 'contend');
    },
    mintGateRows() {
      return this.rows.filter(r => (r.resource_key || '').indexOf('mint:intent:') === 0);
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>写闸争用</h2>
        <p class="hint">并发位「修链risk_no_mint_block争用」：争用败者只占位（contend），正式栏禁写</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 写闸争用</summary>
        <ul>
          <li>acquire：持闸成功，唯一可落笔正式栏</li>
          <li>contend：败者占位事件，不顶替持闸人、不写正式凭证</li>
          <li>风控占位持有者固定为 <span class="mono">risk-guard</span>，高旗在悬期间正式铸全拒</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="stat-grid">
        <div class="stat"><span>铸造写闸事件</span><b>{{ mintGateRows.length }}</b></div>
        <div class="stat"><span>败者占位（contend）</span><b>{{ contendRows.length }}</b></div>
        <div class="stat"><span>当前持闸键</span><b>{{ active.length }}</b></div>
      </div>

      <table class="data-table" v-if="filtered.length">
        <thead><tr><th>ID</th><th>资源键</th><th>持有者</th><th>动作</th><th>事由</th></tr></thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id" :class="{ 'row-contend': r.action === 'contend', 'row-risk': r.holder === 'risk-guard' }">
            <td>{{ r.id }}</td>
            <td class="mono">{{ r.resource_key }}</td>
            <td class="mono">{{ r.holder }}</td>
            <td>
              <span :class="['lamp', r.action === 'contend' ? 'lamp-amber' : 'lamp-green']">{{ r.action }}</span>
            </td>
            <td>{{ r.reason || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无记录</p>
    </section>
  `,
  async mounted() { await this.reload(); },
  watch: { refreshKey() { this.reload(); } },
  methods: {
    async reload() {
      try {
        const [events, held] = await Promise.all([
          BridgeAPI.list_locks(),
          BridgeAPI.active_locks(),
        ]);
        this.rows = events;
        this.active = held;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};

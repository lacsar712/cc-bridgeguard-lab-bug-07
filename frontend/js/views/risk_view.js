const BGRiskView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    blockingCount() {
      return this.rows.filter(r => r.mint_blocked === true).length;
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>风险旗标</h2>
        <p class="hint">高旗（level=high 且在悬）必拦铸造写口；本页拦截态由后端派生，禁止页面改色凑绿</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 风险旗标</summary>
        <p>阈值痕：仅 high 级在悬旗标拦截正式铸造，medium/low 只观测。降旗后写口恢复，禁先铸后降旗。</p>
        <ul>
          <li>当前拦铸旗标：<b>{{ blockingCount }}</b></li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="risk-banner block" v-if="blockingCount > 0">
        高风险旗标在悬：铸造正式写口已拦（{{ blockingCount }} 条），仅许影子草案
      </div>
      <div class="risk-banner ok" v-else>无在悬高旗，铸造写口口径已齐</div>

      <table class="data-table" v-if="filtered.length">
        <thead><tr><th>ID</th><th>旗标号</th><th>意图</th><th>等级</th><th>状态</th><th>铸造写口</th></tr></thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id" :class="{ 'row-blocked': r.mint_blocked }">
            <td>{{ r.id }}</td>
            <td class="mono">{{ r.flag_code }}</td>
            <td>{{ r.intent_id ?? '—' }}</td>
            <td>{{ r.level }}</td>
            <td>{{ r.status }}</td>
            <td>
              <span :class="['lamp', r.mint_blocked ? 'lamp-red' : 'lamp-green']">
                {{ r.mint_blocked ? '拦铸中' : '放行' }}
              </span>
            </td>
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
        this.rows = await BridgeAPI.list_risk();
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};

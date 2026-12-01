const BGRelayersView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], gate: { held: [], contend: [], placeholder_count: 0 }, error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>中继节点</h2>
        <p class="hint">中继执行铸造写闸：高旗拦铸与双抢占位在此同屏可查</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 中继节点与 mint 写闸</summary>
        <ul>
          <li>当前 mint 写闸持键：<b>{{ gate.held.length }}</b></li>
          <li>争用败者占位（contend）：<b>{{ gate.placeholder_count }}</b>，败者禁落正式铸</li>
          <li>风控持闸（risk-guard）期间，任何中继的正式铸造请求整笔拒写</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <h3 class="sub-head">铸造写闸（mint gate）争用</h3>
      <table class="data-table" v-if="gate.held.length || gate.contend.length">
        <thead><tr><th>资源键</th><th>持有者</th><th>事由</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in gate.held.concat(gate.contend)" :key="(r.resource_key || '') + i"
              :class="{ 'row-risk': r.holder === 'risk-guard' }">
            <td class="mono">{{ r.resource_key }}</td>
            <td class="mono">{{ r.holder }}</td>
            <td>{{ r.reason || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无 mint 写闸争用</p>

      <h3 class="sub-head">中继台账</h3>
      <table class="data-table" v-if="filtered.length">
        <thead><tr><th>ID</th><th>中继号</th><th>桥</th><th>端点</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id">
            <td>{{ r.id }}</td>
            <td class="mono">{{ r.relayer_code }}</td>
            <td>{{ r.bridge_code }}</td>
            <td class="mono">{{ r.endpoint }}</td>
            <td>
              <span :class="['lamp', r.status === 'online' ? 'lamp-green' : (r.status === 'degraded' ? 'lamp-amber' : 'lamp-red')]">
                {{ r.status }}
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
        const [relayers, gate] = await Promise.all([
          BridgeAPI.list_relayers(),
          BridgeAPI.mint_gate(),
        ]);
        this.rows = relayers;
        this.gate = gate;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};

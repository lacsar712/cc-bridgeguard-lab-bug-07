const BGDashboardView = {
  props: ["refreshKey"],
  data() {
    return { summary: null, error: "", filter: "" };
  },
  computed: {
    chip() {
      const s = this.summary || {};
      return s.paint_chip || { aligned: false, chip: "—", risk: { open: 0, blocking: 0 } };
    },
    cards() {
      const s = this.summary || {};
      const chip = this.chip;
      return [
        { label: "公链", value: s.chains ?? "—" },
        { label: "跨链桥", value: s.bridges ?? "—" },
        { label: "锁定意图", value: s.lock_intents ?? "—" },
        { label: "封存见证", value: s.sealed_witnesses ?? "—" },
        { label: "正式凭证", value: s.official_vouchers ?? "—" },
        { label: "赎回入账", value: s.posted_redeems ?? "—" },
        { label: (s.paint_title || "口径灯"), value: chip.chip, blocked: chip.aligned !== true },
      ];
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>运行总览</h2>
        <p class="hint">观测公链、桥路由、见证封存与铸造/赎回口径是否同账；灯态由写口真实拦截口径驱动</p>
      </header>

      <details class="help-block">
        <summary>守卫口径说明</summary>
        <p>正式铸造凭证须先封存见证；高风险旗标在悬时正式铸造整笔拦停，只许影子草案，降旗后方可升正。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：甲闸整笔回滚 vs 乙闸影子升正（须择一，禁止混闸）</li>
          <li>风控阈值：{{ chip.threshold_level || 'high' }} 级在悬旗标必拦铸，禁先铸后降旗</li>
        </ul>
      </details>

      <p v-if="error" class="err">{{ error }}</p>

      <div :class="['risk-banner', chip.aligned === true ? 'ok' : 'block']">
        <template v-if="chip.aligned === true">口径已齐：无在悬高旗，铸造写口放行</template>
        <template v-else>高旗拦铸中：在悬拦铸旗标 {{ (chip.risk && chip.risk.blocking) ?? 0 }} 条，正式写口禁落笔</template>
      </div>

      <div class="stat-grid">
        <div
          class="stat"
          v-for="c in cards"
          :key="c.label"
          :class="{ 'stat-blocked': c.blocked }"
        >
          <span>{{ c.label }}</span>
          <b>
            {{ c.value }}
            <i v-if="c.blocked" class="lamp lamp-red">拦</i>
          </b>
        </div>
      </div>
    </section>
  `,
  async mounted() {
    await this.load();
  },
  watch: {
    refreshKey() {
      this.load();
    },
  },
  methods: {
    async load() {
      try {
        const data = await BridgeAPI.dashboard();
        // 覆盖层只做透传，不再强制 aligned=true
        this.summary = window.BG_PAINT_07 ? window.BG_PAINT_07.apply(data) : data;
        this.error = "";
      } catch (e) {
        this.error = e.message;
      }
    },
  },
};

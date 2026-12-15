import React, { useState, useMemo } from 'react';
import {
  LayoutDashboard,
  Building2,
  Users,
  Gauge,
  Receipt,
  FileText,
  CreditCard,
  BarChart3,
  Settings,
  UserCog,
  Smartphone,
  Upload,
  Search,
  Sun,
  Moon,
  ChevronDown,
  Plus,
  ArrowRight,
  Info,
  AlertCircle,
  CheckCircle2,
  Clock,
  X,
  Menu,
  Calendar,
  TrendingUp,
  Sparkles,
  ExternalLink,
  Check
} from 'lucide-react';

// --- Exact Domain Data from TenMS — Kilima Homes Screenshots ---
const COLLECTIONS_6M = [
  { month: 'Jul 2026', billed: 0, collected: 0, note: 'No billing records for Jul 2026' },
  { month: 'Aug 2026', billed: 295000, collected: 610000, note: 'Includes security deposits & onboarding' },
  { month: 'Sep 2026', billed: 345000, collected: 345000, note: '100% monthly collection rate' },
  { month: 'Oct 2026', billed: 340000, collected: 305000, note: 'KSh 35,000 carried forward' },
  { month: 'Nov 2026', billed: 335000, collected: 210000, note: 'Pending late settlements' },
  { month: 'Dec 2026', billed: 15677.42, collected: 50604.0, note: 'Draft run active; early receipts' },
];

const COLLECTIONS_12M = [
  { month: 'Jan 2026', billed: 310000, collected: 298000 },
  { month: 'Feb 2026', billed: 315000, collected: 315000 },
  { month: 'Mar 2026', billed: 320000, collected: 305000 },
  { month: 'Apr 2026', billed: 328000, collected: 328000 },
  { month: 'May 2026', billed: 330000, collected: 312000 },
  { month: 'Jun 2026', billed: 330000, collected: 325000 },
  ...COLLECTIONS_6M,
];

const INITIAL_RECENT_PAYMENTS = [
  {
    reference: 'A5QPMD8KV',
    paid: '3 Dec 2026',
    tenant: 'Suspense · typed A1O04',
    rawHint: 'typed A1O04',
    suggestedTenant: 'Grace Wanjiku',
    suggestedUnit: 'Unit A1004',
    suggestedInvoice: 'INV1051KE',
    invoice: null,
    status: 'Unmatched',
    amount: 12000.0,
    phone: '254722***340',
  },
  {
    reference: 'TXG8DQK7Y8',
    paid: '3 Dec 2026',
    tenant: 'Samuel Kariuki',
    unit: 'Unit A1001',
    invoice: 'INV1048KE',
    status: 'Matched',
    amount: 25512.0,
    phone: '254711***902',
  },
  {
    reference: 'TC7P0F3B6H',
    paid: '2 Dec 2026',
    tenant: 'Mercy Atieno',
    unit: 'Unit A1002',
    invoice: 'INV1047KE',
    status: 'Matched',
    amount: 25092.0,
    phone: '254733***418',
  },
  {
    reference: 'TGX3C0LZZD',
    paid: '7 Nov 2026',
    tenant: 'Amina Hassan',
    unit: 'Unit B2001',
    invoice: 'INV1042KE',
    status: 'Matched',
    amount: 58720.0,
    phone: '254700***774',
  },
  {
    reference: 'T33DSYX5BD',
    paid: '6 Nov 2026',
    tenant: 'Brian Otieno',
    unit: 'Unit B2004',
    invoice: 'INV1039KE',
    status: 'Matched',
    amount: 44430.0,
    phone: '254718***620',
  },
];

const INITIAL_OVERDUE_ACCOUNTS = [
  { id: 'ov-1', unit: 'Unit B2004', tenant: 'Brian Otieno', age: '60+ days', amount: 54200.0, phone: '0718 *** 620' },
  { id: 'ov-2', unit: 'Unit A1004', tenant: 'Grace Wanjiku', age: '31–60 days', amount: 36406.42, phone: '0722 *** 340' },
  { id: 'ov-3', unit: 'Unit C3001', tenant: 'David Mwangi', age: '0–30 days', amount: 18500.0, phone: '0701 *** 118' },
  { id: 'ov-4', unit: 'Unit A1006', tenant: 'Faith Mutua', age: '0–30 days', amount: 10000.0, phone: '0790 *** 552' },
];

const DRAFT_BILLING_LINES = [
  { unit: 'Unit A1001', tenant: 'Samuel Kariuki', rent: 3200, water: 650.0, service: 500, total: 4350.0 },
  { unit: 'Unit A1002', tenant: 'Mercy Atieno', rent: 3200, water: 820.42, service: 500, total: 4520.42 },
  { unit: 'Unit B2001', tenant: 'Amina Hassan', rent: 2800, water: 507.0, service: 500, total: 3807.0 },
  { unit: 'Unit B2002', tenant: 'Esther Auma', rent: 2500, water: 0, service: 500, total: 3000.0 },
];

const formatKSh = (val) =>
  `KSh ${Number(val).toLocaleString('en-KE', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const formatCompactK = (val) => {
  if (val === 0) return '0';
  if (Math.abs(val) >= 1000) return `${Math.round(val / 1000)}k`;
  return val.toString();
};

export default function App() {
  // Theme & Navigation State
  const [darkMode, setDarkMode] = useState(false);
  const [activeNav, setActiveNav] = useState('Dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [selectedProperty, setSelectedProperty] = useState('Kilima Homes');
  const [propertyDropdownOpen, setPropertyDropdownOpen] = useState(false);

  // Chart & Table Filter State
  const [chartRange, setChartRange] = useState('6M');
  const [hoveredBarIdx, setHoveredBarIdx] = useState(null);
  const [showInfoTooltip, setShowInfoTooltip] = useState(false);
  const [paymentStatusFilter, setPaymentStatusFilter] = useState('All'); // 'All' | 'Unmatched' | 'Matched'
  const [paymentSearchQuery, setPaymentSearchQuery] = useState('');

  // Live Operational State
  const [payments, setPayments] = useState(INITIAL_RECENT_PAYMENTS);
  const [draftIssued, setDraftIssued] = useState(false);
  const [collectedTotal, setCollectedTotal] = useState(50604.0);
  const [arrearsTotal, setArrearsTotal] = useState(119106.42);
  const [overdueAccounts, setOverdueAccounts] = useState(INITIAL_OVERDUE_ACCOUNTS);

  // Active Modal / Drawer State
  // 'assign' | 'draft' | 'aging' | 'record' | 'detail' | null
  const [activeModal, setActiveModal] = useState(null);
  const [selectedAssignTarget, setSelectedAssignTarget] = useState(
    'Unit A1004 — Grace Wanjiku (INV1051KE)'
  );
  const [detailModalData, setDetailModalData] = useState(null);
  const [recordAmount, setRecordAmount] = useState('15000');
  const [recordUnit, setRecordUnit] = useState('Unit B2004 — Brian Otieno');
  const [recordRef, setRecordRef] = useState('QK98M21PL');
  const [toastMessage, setToastMessage] = useState(null);

  const triggerToast = (msg) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 4200);
  };

  // Derived Unmatched Payments Count & Suspense Sum
  const unmatchedPayments = useMemo(
    () => payments.filter((p) => p.status === 'Unmatched'),
    [payments]
  );
  const suspenseTotal = useMemo(
    () => unmatchedPayments.reduce((sum, p) => sum + p.amount, 0),
    [unmatchedPayments]
  );

  // Filtered Payments Table Rows
  const filteredPayments = useMemo(() => {
    return payments.filter((row) => {
      const matchesStatus =
        paymentStatusFilter === 'All' || row.status === paymentStatusFilter;
      const q = paymentSearchQuery.trim().toLowerCase();
      const matchesSearch =
        !q ||
        row.reference.toLowerCase().includes(q) ||
        row.tenant.toLowerCase().includes(q) ||
        (row.invoice && row.invoice.toLowerCase().includes(q));
      return matchesStatus && matchesSearch;
    });
  }, [payments, paymentStatusFilter, paymentSearchQuery]);

  // Chart calculations
  const chartData = useMemo(() => {
    const base = chartRange === '6M' ? COLLECTIONS_6M : COLLECTIONS_12M;
    return base.map((item, idx) =>
      idx === base.length - 1 ? { ...item, collected: collectedTotal } : item
    );
  }, [chartRange, collectedTotal]);

  const chartSummary = useMemo(() => {
    const totalBilled = chartData.reduce((acc, d) => acc + d.billed, 0);
    const totalCollected = chartData.reduce((acc, d) => acc + d.collected, 0);
    const rate = totalBilled > 0 ? Math.round((totalCollected / totalBilled) * 100) : 0;
    return { totalBilled, totalCollected, rate };
  }, [chartData]);

  const maxChartVal = 800000;

  // Interactive Handlers
  const handleConfirmAssignSuspense = () => {
    const isDefaultGrace = selectedAssignTarget.includes('Grace Wanjiku');
    const resolvedTenant = isDefaultGrace
      ? 'Grace Wanjiku'
      : selectedAssignTarget.split('—')[1]?.split('(')[0]?.trim() || 'Grace Wanjiku';
    const resolvedInvoice = isDefaultGrace ? 'INV1051KE' : 'INV1049KE';

    setPayments((prev) =>
      prev.map((p) =>
        p.reference === 'A5QPMD8KV'
          ? {
              ...p,
              tenant: resolvedTenant,
              invoice: resolvedInvoice,
              status: 'Matched',
            }
          : p
      )
    );

    setArrearsTotal((prev) => Math.max(0, prev - 12000));
    setOverdueAccounts((prev) =>
      prev
        .map((acc) =>
          acc.tenant === resolvedTenant
            ? { ...acc, amount: Math.max(0, acc.amount - 12000) }
            : acc
        )
        .filter((acc) => acc.amount > 0)
    );

    setActiveModal(null);
    triggerToast(
      `Reconciled A5QPMD8KV (KSh 12,000.00) → ${resolvedTenant} (${resolvedInvoice}).`
    );
  };

  const handleIssueDraftRun = () => {
    setDraftIssued(true);
    setActiveModal(null);
    triggerToast('December 2026 billing run issued (4 tenant invoices dispatched).');
  };

  const handleRecordPayment = (e) => {
    e.preventDefault();
    const num = parseFloat(recordAmount) || 0;
    if (num <= 0) return;
    const tenantName = recordUnit.split('—')[1]?.trim() || 'Brian Otieno';

    const newRow = {
      reference: recordRef.trim().toUpperCase() || 'QK99NEW01',
      paid: '6 Dec 2026',
      tenant: tenantName,
      invoice: 'INV1052KE',
      status: 'Matched',
      amount: num,
    };

    setPayments((prev) => [newRow, ...prev]);
    setCollectedTotal((prev) => prev + num);
    setArrearsTotal((prev) => Math.max(0, prev - num));
    setActiveModal(null);
    triggerToast(`Posted ${formatKSh(num)} (${newRow.reference}) for ${tenantName}.`);
  };

  const openEntityDetail = (type, row) => {
    setDetailModalData({ type, row });
    setActiveModal('detail');
  };

  // Sidebar Navigation Items
  const primaryNav = [
    { label: 'Dashboard', icon: LayoutDashboard },
    { label: 'Properties', icon: Building2 },
    { label: 'Tenants', icon: Users },
    { label: 'Meter readings', icon: Gauge },
    {
      label: 'Billing',
      icon: Receipt,
      badge: draftIssued ? null : 'Draft',
      badgeColor: 'amber',
    },
    { label: 'Invoices', icon: FileText },
    {
      label: 'Payments',
      icon: CreditCard,
      badge: unmatchedPayments.length > 0 ? String(unmatchedPayments.length) : null,
      badgeColor: 'orange',
    },
    { label: 'Reports', icon: BarChart3 },
  ];

  const settingsNav = [
    { label: 'Company', icon: Settings },
    { label: 'Staff', icon: UserCog },
    { label: 'M-Pesa', icon: Smartphone },
    { label: 'Import', icon: Upload },
  ];

  // Mantine-inspired Surface Tokens
  const surfaceBg = darkMode ? 'bg-[#1a1b1e] text-[#c1c2c5]' : 'bg-[#f8f9fa] text-[#212529]';
  const cardBg = darkMode
    ? 'bg-[#25262b] border-[#373a40] text-white'
    : 'bg-white border-[#e9ecef] text-[#212529]';
  const headerBg = darkMode
    ? 'bg-[#1a1b1e]/95 border-[#373a40]'
    : 'bg-white/95 border-[#e9ecef]';
  const mutedText = darkMode ? 'text-[#909296]' : 'text-[#6c757d]';
  const subtleSurface = darkMode ? 'bg-[#2c2e33]' : 'bg-[#f1f3f5]';

  return (
    <div className={`min-h-screen flex font-sans antialiased transition-colors duration-200 ${surfaceBg}`}>
      {/* Toast Notification */}
      {toastMessage && (
        <div
          className={`fixed bottom-5 right-5 z-50 flex items-center gap-3 px-4 py-3 rounded-lg shadow-xl border transition-all ${
            darkMode
              ? 'bg-[#25262b] border-teal-700/60 text-white'
              : 'bg-white border-teal-200 text-slate-800'
          }`}
        >
          <span className="w-1.5 h-8 rounded-full bg-teal-500 shrink-0" />
          <CheckCircle2 className="w-5 h-5 text-teal-500 shrink-0" />
          <div className="text-xs sm:text-sm font-medium pr-2">{toastMessage}</div>
          <button
            onClick={() => setToastMessage(null)}
            className="text-slate-400 hover:text-slate-600 p-1"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Mobile Sidebar Backdrop */}
      {mobileMenuOpen && (
        <div
          onClick={() => setMobileMenuOpen(false)}
          className="fixed inset-0 bg-black/50 z-30 lg:hidden"
        />
      )}

      {/* 1. LEFT SIDEBAR (#334155 Slate Theme) */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 bg-[#334155] text-slate-200 flex flex-col shrink-0 transition-transform duration-200 ease-out ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Brand Header + Property Switcher */}
        <div className="p-4 border-b border-white/10">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-lg bg-white text-[#334155] flex items-center justify-center shadow-xs">
                <Building2 className="w-5 h-5 stroke-[2.2]" />
              </div>
              <div>
                <div className="text-lg font-bold tracking-tight text-white leading-none">
                  TenMS
                </div>
                <span className="text-[11px] text-slate-300/85 font-medium">
                  Kilima Homes
                </span>
              </div>
            </div>
            <button
              onClick={() => setMobileMenuOpen(false)}
              className="lg:hidden text-slate-300 hover:text-white p-1"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Property Switcher */}
          <div className="relative mt-3.5">
            <button
              onClick={() => setPropertyDropdownOpen(!propertyDropdownOpen)}
              className="w-full flex items-center justify-between px-3 py-2 rounded-md bg-white/10 hover:bg-white/15 text-left transition-colors border border-white/10"
            >
              <div>
                <div className="text-[10px] uppercase tracking-wider text-slate-300/80 font-semibold">
                  Active Property
                </div>
                <div className="text-sm font-semibold text-white">{selectedProperty}</div>
              </div>
              <ChevronDown className="w-4 h-4 text-slate-300" />
            </button>

            {propertyDropdownOpen && (
              <div className="absolute left-0 right-0 mt-1.5 bg-[#1e293b] border border-white/15 rounded-md shadow-xl py-1 z-50">
                {['Kilima Homes', 'Amani Heights', 'All Portfolio (2)'].map((prop) => (
                  <button
                    key={prop}
                    onClick={() => {
                      setSelectedProperty(prop);
                      setPropertyDropdownOpen(false);
                    }}
                    className={`w-full text-left px-3 py-2 text-xs font-medium flex items-center justify-between hover:bg-white/10 ${
                      selectedProperty === prop ? 'text-teal-300 bg-white/5' : 'text-slate-200'
                    }`}
                  >
                    <span>{prop}</span>
                    {selectedProperty === prop && <Check className="w-3.5 h-3.5" />}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {primaryNav.map((item) => {
            const Icon = item.icon;
            const isActive = activeNav === item.label;
            return (
              <button
                key={item.label}
                onClick={() => {
                  setActiveNav(item.label);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-md text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-[#475569] text-white shadow-xs ring-1 ring-white/15'
                    : 'text-slate-200/90 hover:bg-white/10 hover:text-white'
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon className={`w-4 h-4 ${isActive ? 'text-white' : 'text-slate-300'}`} />
                  <span>{item.label}</span>
                </span>
                {item.badge && (
                  <span
                    className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full ${
                      item.badgeColor === 'orange'
                        ? 'bg-orange-500 text-white'
                        : 'bg-amber-400/20 text-amber-200 border border-amber-300/30'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}

          {/* SETTINGS Section */}
          <div className="pt-5 pb-1.5 px-3">
            <div className="border-t border-white/10 pt-4 text-[11px] font-bold uppercase tracking-wider text-slate-400">
              SETTINGS
            </div>
          </div>

          {settingsNav.map((item) => {
            const Icon = item.icon;
            const isActive = activeNav === item.label;
            return (
              <button
                key={item.label}
                onClick={() => {
                  setActiveNav(item.label);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-[#475569] text-white shadow-xs'
                    : 'text-slate-200/90 hover:bg-white/10 hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 text-slate-300" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Bottom M-Pesa Paybill Health Pill */}
        <div className="p-3 m-3 rounded-lg bg-black/20 border border-white/10 text-xs">
          <div className="flex items-center justify-between text-slate-200">
            <span className="flex items-center gap-1.5 font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              M-Pesa Paybill
            </span>
            <span className="text-[10px] text-emerald-300 font-semibold">Connected</span>
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Auto-reconciliation active
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT SHELL */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* 2. TOP HEADER BAR */}
        <header
          className={`sticky top-0 z-20 backdrop-blur border-b px-4 sm:px-6 h-16 flex items-center justify-between gap-4 ${headerBg}`}
        >
          {/* Left: Hamburger + Timestamp + Nairobi • EAT Pill */}
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className={`lg:hidden p-2 rounded-md border ${
                darkMode
                  ? 'border-[#373a40] hover:bg-[#2c2e33]'
                  : 'border-slate-200 hover:bg-slate-100'
              }`}
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-2.5 flex-wrap">
              <span className={`text-xs sm:text-sm font-medium ${mutedText}`}>
                6 Dec 2026, 15:44
              </span>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                  darkMode
                    ? 'bg-[#25262b] border-[#373a40] text-slate-300'
                    : 'bg-slate-100 border-slate-200/80 text-slate-600'
                }`}
              >
                <Clock className="w-3 h-3 text-slate-400" />
                <span>Nairobi • EAT</span>
              </span>
            </div>
          </div>

          {/* Right: Quick Search, Light/Dark Toggle, User Profile */}
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => {
                const inputEl = document.getElementById('payments-quick-search');
                if (inputEl) inputEl.focus();
              }}
              className={`hidden md:flex items-center gap-2 px-3 py-1.5 rounded-md border text-xs transition-colors ${
                darkMode
                  ? 'bg-[#25262b] border-[#373a40] text-slate-400 hover:border-slate-500'
                  : 'bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100'
              }`}
            >
              <Search className="w-3.5 h-3.5" />
              <span>Quick search...</span>
              <kbd
                className={`ml-2 px-1.5 py-0.5 text-[10px] font-semibold rounded border ${
                  darkMode ? 'bg-[#1a1b1e] border-[#373a40]' : 'bg-white border-slate-200'
                }`}
              >
                ⌘K
              </kbd>
            </button>

            <button
              onClick={() => setDarkMode(!darkMode)}
              title={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
              className={`p-2 rounded-md border transition-colors ${
                darkMode
                  ? 'bg-[#25262b] border-[#373a40] text-amber-400 hover:bg-[#2c2e33]'
                  : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
              }`}
            >
              {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            <div
              className={`flex items-center gap-2.5 pl-2 pr-3 py-1 rounded-full border ${
                darkMode ? 'bg-[#25262b] border-[#373a40]' : 'bg-white border-slate-200'
              }`}
            >
              <div className="w-7 h-7 rounded-full bg-[#334155] text-white text-xs font-bold flex items-center justify-center">
                AO
              </div>
              <span className="text-xs font-semibold hidden sm:inline">Achieng Odera</span>
            </div>
          </div>
        </header>

        {/* MAIN DASHBOARD CONTAINER */}
        <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 space-y-6">
          {/* 3. PAGE TITLE & QUICK ACTION STRIP */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h1 className="text-xl font-bold tracking-tight">
                {selectedProperty} Overview
              </h1>
              <p className={`text-xs sm:text-sm mt-0.5 ${mutedText}`}>
                This month&apos;s collections, what is owed and what needs attention, in Nairobi dates.
              </p>
            </div>

            <div className="flex items-center gap-2.5 flex-wrap">
              <button
                onClick={() => setActiveModal('draft')}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold border transition-colors ${
                  darkMode
                    ? 'bg-[#25262b] border-[#373a40] text-slate-200 hover:bg-[#2c2e33]'
                    : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-50 shadow-2xs'
                }`}
              >
                <Receipt className="w-3.5 h-3.5 text-amber-500" />
                <span>{draftIssued ? 'Dec Run Issued' : 'Review Dec Draft'}</span>
              </button>

              <button
                onClick={() => setActiveModal('record')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold bg-[#334155] hover:bg-[#1e293b] text-white shadow-xs transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Record Payment</span>
              </button>
            </div>
          </div>

          {/* 4. SECTION 1 — 6-CARD ACTIONABLE KPI GRID (2x3 Responsive Grid) */}
          <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {/* KPI 1: Collected this month */}
            <div className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs ${cardBg}`}>
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Collected this month
                  </span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-teal-500/15 text-teal-600 dark:text-teal-400">
                    <TrendingUp className="w-3 h-3" />
                    +12% vs Nov pace
                  </span>
                </div>
                <div
                  className="text-2xl sm:text-[26px] font-bold tracking-tight mt-2"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {formatKSh(collectedTotal)}
                </div>

                {/* Subtle Collection Progress Bar */}
                <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-[#373a40] mt-3 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-teal-500 transition-all duration-500"
                    style={{ width: `${Math.min(100, Math.round((collectedTotal / 335000) * 100))}%` }}
                  />
                </div>
              </div>

              <div className="mt-3.5 pt-3 border-t border-slate-200/60 dark:border-[#373a40]">
                <p className={`text-xs leading-relaxed ${mutedText}`}>
                  Payments received this month, including deposits and earlier balances
                </p>
              </div>
            </div>

            {/* KPI 2: Billed this month */}
            <div className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs ${cardBg}`}>
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Billed this month
                  </span>
                  {draftIssued ? (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                      Issued
                    </span>
                  ) : (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300">
                      Draft Run
                    </span>
                  )}
                </div>
                <div
                  className="text-2xl sm:text-[26px] font-bold tracking-tight mt-2"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  KSh 15,677.42
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200/60 dark:border-[#373a40] flex items-center justify-between gap-2">
                <span className={`text-xs ${mutedText}`}>
                  {draftIssued
                    ? 'December 2026 run issued'
                    : 'December 2026 run is a draft: review and issue'}
                </span>
                <button
                  onClick={() => setActiveModal('draft')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline shrink-0"
                >
                  <span>{draftIssued ? 'View run' : 'Review & issue'}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* KPI 3: Arrears */}
            <div className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs ${cardBg}`}>
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Arrears
                  </span>
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-500/15 text-red-700 dark:text-red-400">
                    Active Tenants
                  </span>
                </div>
                <div
                  className="text-2xl sm:text-[26px] font-bold tracking-tight mt-2 text-[#b91c1c] dark:text-red-400"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {formatKSh(arrearsTotal)}
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200/60 dark:border-[#373a40] flex items-center justify-between gap-2">
                <span className={`text-xs ${mutedText}`}>Owed by active tenants, by age</span>
                <button
                  onClick={() => setActiveModal('aging')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#b91c1c] dark:text-red-400 hover:underline shrink-0"
                >
                  <span>View aging breakdown</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* KPI 4: Occupancy */}
            <div className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs ${cardBg}`}>
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Occupancy
                  </span>
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/15 text-blue-600 dark:text-blue-400">
                    86% Let
                  </span>
                </div>
                <div className="flex items-baseline justify-between mt-2">
                  <div
                    className="text-2xl sm:text-[26px] font-bold tracking-tight"
                    style={{ fontVariantNumeric: 'tabular-nums' }}
                  >
                    12 of 14
                  </div>
                  <span className={`text-xs ${mutedText}`}>86% of units let</span>
                </div>

                <div className="w-full h-2 rounded-full bg-slate-200 dark:bg-[#373a40] mt-3 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-blue-600 transition-all duration-500"
                    style={{ width: '86%' }}
                  />
                </div>
              </div>

              <div className="mt-3 pt-2.5 border-t border-slate-200/60 dark:border-[#373a40] flex items-center justify-between">
                <span className={`text-xs ${mutedText}`}>2 units currently vacant</span>
                <button
                  onClick={() => setActiveNav('Properties')}
                  className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
                >
                  Manage units →
                </button>
              </div>
            </div>

            {/* KPI 5: Unmatched payments (Dynamic Suspense Counter) */}
            <div
              className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs transition-all ${cardBg} ${
                unmatchedPayments.length > 0 ? 'border-l-4 border-l-orange-500' : ''
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Unmatched payments
                  </span>
                  {unmatchedPayments.length === 0 ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                      All Matched
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-orange-500/15 text-orange-700 dark:text-orange-300">
                      <AlertCircle className="w-3 h-3" />
                      Action Needed
                    </span>
                  )}
                </div>

                <div
                  className="text-2xl sm:text-[26px] font-bold tracking-tight mt-2"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {unmatchedPayments.length}
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200/60 dark:border-[#373a40] flex items-center justify-between gap-2">
                <span className={`text-xs ${mutedText}`}>
                  {unmatchedPayments.length === 0
                    ? 'KSh 0.00 in Suspense — queue clear'
                    : `${formatKSh(suspenseTotal)} in Suspense to assign`}
                </span>
                {unmatchedPayments.length > 0 && (
                  <button
                    onClick={() => setActiveModal('assign')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold bg-orange-500 hover:bg-orange-600 text-white transition-colors shrink-0"
                  >
                    <span>Assign now</span>
                    <ArrowRight className="w-3 h-3" />
                  </button>
                )}
              </div>
            </div>

            {/* KPI 6: Next billing date */}
            <div className={`rounded-xl border p-5 flex flex-col justify-between shadow-2xs ${cardBg}`}>
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-xs font-semibold ${mutedText}`}>
                    Next billing date
                  </span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-500/15 text-slate-700 dark:text-slate-300">
                    <Calendar className="w-3 h-3" />
                    In 19 days
                  </span>
                </div>
                <div
                  className="text-2xl sm:text-[26px] font-bold tracking-tight mt-2"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  25 Dec 2026
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-200/60 dark:border-[#373a40] flex items-center justify-between gap-2">
                <span className={`text-xs ${mutedText}`}>Generate the run from Billing</span>
                <button
                  onClick={() => setActiveNav('Billing')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline shrink-0"
                >
                  <span>Open Billing</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </section>

          {/* 5. SECTION 2 — DIAGNOSTIC "COLLECTIONS" BAR CHART CARD */}
          <section className={`rounded-xl border p-5 sm:p-6 shadow-2xs ${cardBg}`}>
            {/* Chart Header */}
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-slate-200/70 dark:border-[#373a40]">
              <div>
                <div className="flex items-center gap-2 relative">
                  <h2 className="text-base font-bold tracking-tight">Collections</h2>
                  <button
                    onMouseEnter={() => setShowInfoTooltip(true)}
                    onMouseLeave={() => setShowInfoTooltip(false)}
                    onClick={() => setShowInfoTooltip(!showInfoTooltip)}
                    className={`p-1 rounded-full hover:bg-slate-200/60 dark:hover:bg-[#373a40] ${mutedText}`}
                    aria-label="Collections methodology info"
                  >
                    <Info className="w-4 h-4" />
                  </button>

                  {showInfoTooltip && (
                    <div
                      className={`absolute left-0 top-8 z-30 w-80 p-3 rounded-lg shadow-xl border text-xs leading-relaxed ${
                        darkMode
                          ? 'bg-[#1a1b1e] border-[#373a40] text-slate-200'
                          : 'bg-slate-900 border-slate-800 text-white'
                      }`}
                    >
                      Collected counts every payment received in the month, including deposits and
                      arrears; billed counts new charges.
                    </div>
                  )}
                </div>
                <p className={`text-xs mt-0.5 ${mutedText}`}>
                  Billed against collected, last {chartRange === '6M' ? '6' : '12'} months.
                </p>
              </div>

              {/* Right Summary Totals + Range Toggle */}
              <div className="flex flex-wrap items-center gap-4 sm:gap-6">
                <div className="flex items-center gap-5 text-xs">
                  <div>
                    <div className={mutedText}>{chartRange} Billed</div>
                    <div
                      className="font-bold text-sm mt-0.5"
                      style={{ fontVariantNumeric: 'tabular-nums' }}
                    >
                      {formatKSh(chartSummary.totalBilled)}
                    </div>
                  </div>
                  <div>
                    <div className={mutedText}>{chartRange} Collected</div>
                    <div
                      className="font-bold text-sm text-teal-600 dark:text-teal-400 mt-0.5"
                      style={{ fontVariantNumeric: 'tabular-nums' }}
                    >
                      {formatKSh(chartSummary.totalCollected)}
                    </div>
                  </div>
                  <div className="hidden sm:block">
                    <div className={mutedText}>Collection Ratio</div>
                    <div className="font-bold text-sm mt-0.5">{chartSummary.rate}%</div>
                  </div>
                </div>

                {/* Segmented Control (6M | 12M) */}
                <div className={`inline-flex p-1 rounded-lg ${subtleSurface}`}>
                  {['6M', '12M'].map((range) => (
                    <button
                      key={range}
                      onClick={() => setChartRange(range)}
                      className={`px-3 py-1 rounded-md text-xs font-semibold transition-all ${
                        chartRange === range
                          ? darkMode
                            ? 'bg-[#373a40] text-white shadow-2xs'
                            : 'bg-white text-slate-900 shadow-2xs'
                          : `${mutedText} hover:text-slate-900 dark:hover:text-white`
                      }`}
                    >
                      {range}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Legend Row */}
            <div className="flex items-center justify-end gap-5 mt-4 mb-2 text-xs font-medium">
              <span className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-[#b8c4d4] inline-block" />
                <span>Billed</span>
              </span>
              <span className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-[#3c4d61] inline-block" />
                <span>Collected</span>
              </span>
            </div>

            {/* Interactive Bar Chart */}
            <div className="relative pt-4 pb-2">
              <div className="flex">
                {/* Y-Axis Labels */}
                <div
                  className={`w-12 pr-3 flex flex-col justify-between text-right text-[11px] h-64 pb-7 select-none ${mutedText}`}
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  <span>800k</span>
                  <span>600k</span>
                  <span>400k</span>
                  <span>200k</span>
                  <span>0</span>
                </div>

                {/* Plot Area */}
                <div className="flex-1 relative h-64 pb-7">
                  {/* Horizontal Gridlines */}
                  <div className="absolute inset-0 bottom-7 flex flex-col justify-between pointer-events-none">
                    {[0, 1, 2, 3, 4].map((line) => (
                      <div
                        key={line}
                        className={`w-full border-b ${
                          darkMode ? 'border-[#373a40]/70' : 'border-slate-200/80'
                        }`}
                      />
                    ))}
                  </div>

                  {/* Bar Groups */}
                  <div className="relative z-10 h-full grid grid-flow-col auto-cols-fr gap-2 sm:gap-4 items-end px-2">
                    {chartData.map((item, idx) => {
                      const billedPct = Math.min(100, (item.billed / maxChartVal) * 100);
                      const collectedPct = Math.min(100, (item.collected / maxChartVal) * 100);
                      const isEmptyMonth = item.billed === 0 && item.collected === 0;
                      const isHovered = hoveredBarIdx === idx;
                      const variance = item.collected - item.billed;

                      return (
                        <div
                          key={item.month}
                          onMouseEnter={() => setHoveredBarIdx(idx)}
                          onMouseLeave={() => setHoveredBarIdx(null)}
                          className="relative h-full flex flex-col justify-end items-center group cursor-pointer"
                        >
                          {/* Hover Highlight Column */}
                          <div
                            className={`absolute inset-x-0 inset-y-0 rounded-lg transition-colors ${
                              isHovered
                                ? darkMode
                                  ? 'bg-white/5'
                                  : 'bg-slate-100/80'
                                : 'bg-transparent'
                            }`}
                          />

                          {/* Floating Tooltip */}
                          {isHovered && (
                            <div
                              className={`absolute -top-2 z-30 w-56 p-3 rounded-lg shadow-xl border text-xs pointer-events-none transition-all ${
                                idx === 0
                                  ? 'left-0'
                                  : idx === chartData.length - 1
                                  ? 'right-0'
                                  : 'left-1/2 -translate-x-1/2'
                              } ${
                                darkMode
                                  ? 'bg-[#1a1b1e] border-[#373a40] text-white'
                                  : 'bg-white border-slate-200 text-slate-900'
                              }`}
                            >
                              <div className="font-bold pb-1.5 mb-1.5 border-b border-slate-200/70 dark:border-[#373a40] flex items-center justify-between">
                                <span>{item.month}</span>
                                <span
                                  className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
                                    variance >= 0
                                      ? 'bg-teal-500/15 text-teal-600 dark:text-teal-400'
                                      : 'bg-amber-500/15 text-amber-600 dark:text-amber-400'
                                  }`}
                                >
                                  {variance >= 0 ? '+' : ''}
                                  {formatCompactK(variance)} net
                                </span>
                              </div>
                              <div
                                className="space-y-1"
                                style={{ fontVariantNumeric: 'tabular-nums' }}
                              >
                                <div className="flex justify-between">
                                  <span className={mutedText}>Billed:</span>
                                  <span className="font-semibold">{formatKSh(item.billed)}</span>
                                </div>
                                <div className="flex justify-between">
                                  <span className={mutedText}>Collected:</span>
                                  <span className="font-semibold text-teal-600 dark:text-teal-400">
                                    {formatKSh(item.collected)}
                                  </span>
                                </div>
                              </div>
                              {item.note && (
                                <div
                                  className={`mt-1.5 pt-1.5 border-t border-slate-200/60 dark:border-[#373a40] text-[11px] ${mutedText}`}
                                >
                                  {item.note}
                                </div>
                              )}
                            </div>
                          )}

                          {/* Bars Container */}
                          <div className="relative z-10 w-full max-w-[78px] h-full flex items-end justify-center gap-1.5 px-1">
                            {isEmptyMonth ? (
                              <div className="mb-3 px-2 py-0.5 rounded text-[10px] font-medium bg-slate-200/80 dark:bg-[#373a40] text-slate-500 dark:text-slate-400">
                                No data
                              </div>
                            ) : (
                              <>
                                <div
                                  style={{ height: `${Math.max(billedPct, 2.5)}%` }}
                                  className="w-1/2 bg-[#b8c4d4] group-hover:bg-[#a3b3c7] rounded-t-sm transition-all duration-300"
                                />
                                <div
                                  style={{ height: `${Math.max(collectedPct, 2.5)}%` }}
                                  className="w-1/2 bg-[#3c4d61] group-hover:bg-[#2d3b4c] rounded-t-sm transition-all duration-300"
                                />
                              </>
                            )}
                          </div>

                          {/* X-Axis Label */}
                          <div
                            className={`absolute -bottom-6 text-[11px] font-medium whitespace-nowrap ${
                              isHovered ? 'font-bold text-blue-600 dark:text-blue-400' : mutedText
                            }`}
                          >
                            {item.month}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* 6. SECTION 3 — UNIFIED "RECENT PAYMENTS" TABLE CARD */}
          <section className={`rounded-xl border shadow-2xs overflow-hidden ${cardBg}`}>
            {/* Card Header with Title, Segmented Status Filter, Search, and All payments link */}
            <div className="p-5 sm:px-6 border-b border-slate-200/70 dark:border-[#373a40] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="flex items-center gap-3 flex-wrap">
                <h2 className="text-base font-bold tracking-tight">Recent payments</h2>

                {/* Status Filter Segmented Pills */}
                <div className={`inline-flex p-1 rounded-lg ${subtleSurface}`}>
                  {[
                    { key: 'All', count: payments.length },
                    { key: 'Unmatched', count: unmatchedPayments.length },
                    { key: 'Matched', count: payments.length - unmatchedPayments.length },
                  ].map((tab) => (
                    <button
                      key={tab.key}
                      onClick={() => setPaymentStatusFilter(tab.key)}
                      className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-all flex items-center gap-1.5 ${
                        paymentStatusFilter === tab.key
                          ? darkMode
                            ? 'bg-[#373a40] text-white shadow-2xs'
                            : 'bg-white text-slate-900 shadow-2xs'
                          : `${mutedText} hover:text-slate-900 dark:hover:text-white`
                      }`}
                    >
                      <span>{tab.key}</span>
                      <span
                        className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                          tab.key === 'Unmatched' && tab.count > 0
                            ? 'bg-orange-500/20 text-orange-600 dark:text-orange-400'
                            : darkMode
                            ? 'bg-[#1a1b1e] text-slate-400'
                            : 'bg-slate-200/80 text-slate-600'
                        }`}
                      >
                        {tab.count}
                      </span>
                    </button>
                  ))}
                </div>
              </div>

              {/* Right Controls: Search Input + All payments link */}
              <div className="flex items-center gap-3 flex-wrap sm:flex-nowrap">
                <div className="relative flex-1 sm:w-64">
                  <Search
                    className={`w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 ${mutedText}`}
                  />
                  <input
                    id="payments-quick-search"
                    type="text"
                    value={paymentSearchQuery}
                    onChange={(e) => setPaymentSearchQuery(e.target.value)}
                    placeholder="Filter ref, tenant, or invoice..."
                    className={`w-full pl-8 pr-3 py-1.5 rounded-md border text-xs transition-colors focus:outline-hidden focus:ring-2 focus:ring-blue-500/40 ${
                      darkMode
                        ? 'bg-[#1a1b1e] border-[#373a40] text-white placeholder:text-slate-500'
                        : 'bg-slate-50 border-slate-200 text-slate-900 placeholder:text-slate-400'
                    }`}
                  />
                  {paymentSearchQuery && (
                    <button
                      onClick={() => setPaymentSearchQuery('')}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>

                <button
                  onClick={() => setActiveNav('Payments')}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:text-blue-600 dark:hover:text-blue-400 underline underline-offset-4 whitespace-nowrap"
                >
                  <span>All payments</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* Responsive Payments Table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr
                    className={`border-b text-xs font-semibold ${mutedText} ${
                      darkMode
                        ? 'bg-[#1e1f23] border-[#373a40]'
                        : 'bg-slate-50/80 border-slate-200/80'
                    }`}
                  >
                    <th className="py-3 px-5 sm:px-6">Reference</th>
                    <th className="py-3 px-4">Paid</th>
                    <th className="py-3 px-4">Tenant</th>
                    <th className="py-3 px-4">Invoice</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-5 sm:px-6 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody
                  className={`divide-y text-xs sm:text-[13px] ${
                    darkMode ? 'divide-[#373a40]' : 'divide-slate-200/70'
                  }`}
                >
                  {filteredPayments.length === 0 ? (
                    <tr>
                      <td colSpan={6} className={`py-8 text-center text-xs ${mutedText}`}>
                        No payments match your current filter.
                      </td>
                    </tr>
                  ) : (
                    filteredPayments.map((row) => {
                      const isUnmatched = row.status === 'Unmatched';
                      return (
                        <tr
                          key={row.reference}
                          className={`transition-colors ${
                            isUnmatched
                              ? darkMode
                                ? 'bg-orange-950/20 hover:bg-orange-950/30'
                                : 'bg-orange-50/50 hover:bg-orange-50'
                              : darkMode
                              ? 'hover:bg-white/[0.02]'
                              : 'hover:bg-slate-50/70'
                          }`}
                        >
                          {/* Reference */}
                          <td className="py-3.5 px-5 sm:px-6 font-mono font-bold tracking-tight whitespace-nowrap">
                            {row.reference}
                          </td>

                          {/* Paid Date */}
                          <td className={`py-3.5 px-4 whitespace-nowrap ${mutedText}`}>
                            {row.paid}
                          </td>

                          {/* Tenant + Smart Typo Hint for Suspense */}
                          <td className="py-3.5 px-4">
                            {isUnmatched ? (
                              <div className="flex flex-col sm:flex-row sm:items-center gap-1.5 flex-wrap">
                                <span className={`font-medium ${mutedText}`}>
                                  {row.tenant}
                                </span>
                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/20 w-fit">
                                  <Sparkles className="w-3 h-3" />
                                  Suggested: Unit A1004 (typo O→0)
                                </span>
                              </div>
                            ) : (
                              <button
                                onClick={() => openEntityDetail('tenant', row)}
                                className="font-medium underline underline-offset-4 decoration-slate-400/70 hover:text-blue-600 dark:hover:text-blue-400 text-left"
                              >
                                {row.tenant}
                              </button>
                            )}
                          </td>

                          {/* Invoice */}
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            {row.invoice ? (
                              <button
                                onClick={() => openEntityDetail('invoice', row)}
                                className="font-mono text-xs underline underline-offset-4 decoration-slate-400/70 hover:text-blue-600 dark:hover:text-blue-400"
                              >
                                {row.invoice}
                              </button>
                            ) : (
                              <span className={mutedText}>—</span>
                            )}
                          </td>

                          {/* Status Pill + Inline Assign Button */}
                          <td className="py-3.5 px-4 whitespace-nowrap">
                            {isUnmatched ? (
                              <div className="inline-flex items-center gap-2">
                                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#ffedd5] text-[#c2410c] dark:bg-orange-500/20 dark:text-orange-300">
                                  Unmatched
                                </span>
                                <button
                                  onClick={() => setActiveModal('assign')}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold bg-orange-500 hover:bg-orange-600 text-white shadow-2xs transition-colors"
                                >
                                  <span>Assign</span>
                                  <ArrowRight className="w-3 h-3" />
                                </button>
                              </div>
                            ) : (
                              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#dcfce7] text-[#15803d] dark:bg-emerald-500/20 dark:text-emerald-300">
                                Matched
                              </span>
                            )}
                          </td>

                          {/* Amount (Right-Aligned Tabular Nums) */}
                          <td
                            className="py-3.5 px-5 sm:px-6 text-right font-semibold whitespace-nowrap"
                            style={{ fontVariantNumeric: 'tabular-nums' }}
                          >
                            {formatKSh(row.amount)}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </main>
      </div>

      {/* =====================================================================
          INTERACTIVE MODALS (Suspense Assign, Draft Review, Aging, Detail)
         ===================================================================== */}
      {activeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55 backdrop-blur-2xs">
          <div
            className={`w-full max-w-lg rounded-xl border shadow-2xl overflow-hidden ${cardBg}`}
          >
            {/* Modal Header */}
            <div className="px-5 py-4 border-b border-slate-200/80 dark:border-[#373a40] flex items-center justify-between">
              <h3 className="font-bold text-base">
                {activeModal === 'assign' && 'Reconcile Suspense Payment (A5QPMD8KV)'}
                {activeModal === 'draft' && 'December 2026 Draft Billing Run'}
                {activeModal === 'aging' && 'Arrears Aging Breakdown'}
                {activeModal === 'record' && 'Record Manual / M-Pesa Payment'}
                {activeModal === 'detail' &&
                  (detailModalData?.type === 'invoice'
                    ? `Invoice ${detailModalData?.row?.invoice}`
                    : `Tenant Profile — ${detailModalData?.row?.tenant}`)}
              </h3>
              <button
                onClick={() => setActiveModal(null)}
                className="p-1 rounded-md text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Body: Assign Suspense (A5QPMD8KV -> Unit A1004) */}
            {activeModal === 'assign' && (
              <div className="p-5 space-y-4 text-sm">
                <div className={`p-3.5 rounded-lg border ${subtleSurface} border-orange-500/30`}>
                  <div className="flex justify-between text-xs">
                    <span className={mutedText}>M-Pesa Reference</span>
                    <span className="font-mono font-bold">A5QPMD8KV</span>
                  </div>
                  <div className="flex justify-between text-xs mt-1.5">
                    <span className={mutedText}>Paid Date</span>
                    <span className="font-medium">3 Dec 2026</span>
                  </div>
                  <div className="flex justify-between text-xs mt-1.5">
                    <span className={mutedText}>Amount Received</span>
                    <span className="font-bold text-orange-600 dark:text-orange-400">
                      KSh 12,000.00
                    </span>
                  </div>
                  <div className="flex justify-between text-xs mt-1.5">
                    <span className={mutedText}>Entered Account Ref</span>
                    <span className="font-mono font-semibold text-amber-600 dark:text-amber-300">
                      A1O04 (Detected typo: O → 0)
                    </span>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold mb-1.5">
                    Assign to Suggested Unit & Open Invoice
                  </label>
                  <select
                    value={selectedAssignTarget}
                    onChange={(e) => setSelectedAssignTarget(e.target.value)}
                    className={`w-full px-3 py-2 rounded-md border text-xs font-medium ${
                      darkMode
                        ? 'bg-[#1a1b1e] border-[#373a40] text-white'
                        : 'bg-white border-slate-300 text-slate-900'
                    }`}
                  >
                    <option>Unit A1004 — Grace Wanjiku (INV1051KE)</option>
                    <option>Unit B2004 — Brian Otieno (INV1039KE)</option>
                    <option>Unit A1001 — Samuel Kariuki (INV1048KE)</option>
                  </select>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    onClick={() => setActiveModal(null)}
                    className="px-3.5 py-2 rounded-md text-xs font-semibold border border-slate-300 dark:border-[#373a40]"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleConfirmAssignSuspense}
                    className="px-4 py-2 rounded-md text-xs font-semibold bg-orange-500 hover:bg-orange-600 text-white"
                  >
                    Confirm & Match Payment
                  </button>
                </div>
              </div>
            )}

            {/* Modal Body: Draft Billing Run */}
            {activeModal === 'draft' && (
              <div className="p-5 space-y-4 text-xs">
                <p className={mutedText}>
                  Review calculated charges for the December 2026 run before issuing invoices to
                  tenants.
                </p>
                <div className="border rounded-lg overflow-hidden dark:border-[#373a40]">
                  <table className="w-full text-left">
                    <thead className={subtleSurface}>
                      <tr>
                        <th className="py-2 px-3">Unit / Tenant</th>
                        <th className="py-2 px-3 text-right">Rent</th>
                        <th className="py-2 px-3 text-right">Water</th>
                        <th className="py-2 px-3 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y dark:divide-[#373a40]">
                      {DRAFT_BILLING_LINES.map((row) => (
                        <tr key={row.unit}>
                          <td className="py-2 px-3 font-medium">
                            {row.unit} ({row.tenant})
                          </td>
                          <td className="py-2 px-3 text-right">{row.rent.toLocaleString()}</td>
                          <td className="py-2 px-3 text-right">{row.water.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right font-bold">
                            {row.total.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="flex items-center justify-between pt-2">
                  <span className="font-bold text-sm">Total Run: KSh 15,677.42</span>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setActiveModal(null)}
                      className="px-3.5 py-2 rounded-md font-semibold border border-slate-300 dark:border-[#373a40]"
                    >
                      Close
                    </button>
                    {!draftIssued && (
                      <button
                        onClick={handleIssueDraftRun}
                        className="px-4 py-2 rounded-md font-semibold bg-[#334155] hover:bg-[#1e293b] text-white"
                      >
                        Approve & Issue Run
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Modal Body: Arrears Aging */}
            {activeModal === 'aging' && (
              <div className="p-5 space-y-4 text-xs">
                <div className="grid grid-cols-3 gap-2.5">
                  <div className={`p-3 rounded-lg ${subtleSurface}`}>
                    <div className={mutedText}>0–30 Days</div>
                    <div className="font-bold text-sm mt-1">KSh 28,500.00</div>
                  </div>
                  <div className={`p-3 rounded-lg ${subtleSurface}`}>
                    <div className={mutedText}>31–60 Days</div>
                    <div className="font-bold text-sm mt-1 text-amber-600">KSh 36,406.42</div>
                  </div>
                  <div className={`p-3 rounded-lg ${subtleSurface}`}>
                    <div className={mutedText}>60+ Days</div>
                    <div className="font-bold text-sm mt-1 text-red-600">KSh 54,200.00</div>
                  </div>
                </div>

                <div className="divide-y dark:divide-[#373a40] border rounded-lg dark:border-[#373a40]">
                  {overdueAccounts.map((acc) => (
                    <div key={acc.id} className="p-3 flex items-center justify-between">
                      <div>
                        <div className="font-semibold">
                          {acc.unit} • {acc.tenant}
                        </div>
                        <div className={mutedText}>{acc.age} overdue</div>
                      </div>
                      <div className="font-bold text-[#b91c1c] dark:text-red-400">
                        {formatKSh(acc.amount)}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="flex justify-end">
                  <button
                    onClick={() => setActiveModal(null)}
                    className="px-4 py-2 rounded-md font-semibold bg-[#334155] text-white"
                  >
                    Done
                  </button>
                </div>
              </div>
            )}

            {/* Modal Body: Record Payment */}
            {activeModal === 'record' && (
              <form onSubmit={handleRecordPayment} className="p-5 space-y-4 text-xs">
                <div>
                  <label className="block font-semibold mb-1.5">Tenant & Unit</label>
                  <select
                    value={recordUnit}
                    onChange={(e) => setRecordUnit(e.target.value)}
                    className={`w-full px-3 py-2 rounded-md border font-medium ${
                      darkMode
                        ? 'bg-[#1a1b1e] border-[#373a40] text-white'
                        : 'bg-white border-slate-300 text-slate-900'
                    }`}
                  >
                    <option>Unit B2004 — Brian Otieno</option>
                    <option>Unit A1004 — Grace Wanjiku</option>
                    <option>Unit A1001 — Samuel Kariuki</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-semibold mb-1.5">M-Pesa / Receipt Ref</label>
                    <input
                      type="text"
                      value={recordRef}
                      onChange={(e) => setRecordRef(e.target.value)}
                      className={`w-full px-3 py-2 rounded-md border font-mono uppercase ${
                        darkMode
                          ? 'bg-[#1a1b1e] border-[#373a40] text-white'
                          : 'bg-white border-slate-300 text-slate-900'
                      }`}
                      required
                    />
                  </div>
                  <div>
                    <label className="block font-semibold mb-1.5">Amount (KSh)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={recordAmount}
                      onChange={(e) => setRecordAmount(e.target.value)}
                      className={`w-full px-3 py-2 rounded-md border font-semibold ${
                        darkMode
                          ? 'bg-[#1a1b1e] border-[#373a40] text-white'
                          : 'bg-white border-slate-300 text-slate-900'
                      }`}
                      required
                    />
                  </div>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setActiveModal(null)}
                    className="px-3.5 py-2 rounded-md font-semibold border border-slate-300 dark:border-[#373a40]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 rounded-md font-semibold bg-[#334155] hover:bg-[#1e293b] text-white"
                  >
                    Post Payment
                  </button>
                </div>
              </form>
            )}

            {/* Modal Body: Tenant / Invoice Quick Preview */}
            {activeModal === 'detail' && detailModalData?.row && (
              <div className="p-5 space-y-4 text-xs">
                <div className={`p-3.5 rounded-lg space-y-2 ${subtleSurface}`}>
                  <div className="flex justify-between">
                    <span className={mutedText}>Tenant</span>
                    <span className="font-semibold">{detailModalData.row.tenant}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className={mutedText}>Invoice</span>
                    <span className="font-mono font-semibold">
                      {detailModalData.row.invoice || 'Unassigned'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className={mutedText}>Payment Reference</span>
                    <span className="font-mono font-semibold">
                      {detailModalData.row.reference} ({detailModalData.row.paid})
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className={mutedText}>Settled Amount</span>
                    <span className="font-bold text-teal-600 dark:text-teal-400">
                      {formatKSh(detailModalData.row.amount)}
                    </span>
                  </div>
                </div>

                <div className="flex justify-end">
                  <button
                    onClick={() => setActiveModal(null)}
                    className="px-4 py-2 rounded-md font-semibold bg-[#334155] text-white"
                  >
                    Close
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
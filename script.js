document.addEventListener('DOMContentLoaded', () => {
    const API_BASE =
        window.location.hostname === '127.0.0.1' ||
        window.location.hostname === 'localhost' ||
        window.location.protocol === 'file:'
            ? 'http://127.0.0.1:5000'
            : '';

    // ---- View Navigation ----
    const landingView = document.getElementById('landing-view');
    const appView = document.getElementById('app-view');
    const navGetStarted = document.getElementById('nav-get-started');
    const heroGetStarted = document.getElementById('hero-get-started');
    const backBtn = document.getElementById('back-btn');
    const navLogo = document.getElementById('nav-logo');

    let telemetryLoaded = false;

    function showApp() {
        landingView.classList.add('hidden');
        appView.classList.remove('hidden');
        if (!telemetryLoaded) {
            loadTelemetry();
        }
    }

    function showLanding() {
        appView.classList.add('hidden');
        landingView.classList.remove('hidden');

        const stepper = document.querySelector('.stepper');
        if (stepper) stepper.classList.remove('completed');
        const step2 = document.getElementById('step-2');
        if (step2) {
            step2.classList.add('inactive');
            step2.classList.remove('active');
        }
    }

    navGetStarted.addEventListener('click', showApp);
    heroGetStarted.addEventListener('click', showApp);
    backBtn.addEventListener('click', showLanding);
    if (navLogo) navLogo.addEventListener('click', showLanding);

    // ---- Theme Toggle ----
    const themeToggle = document.getElementById('theme-toggle');
    const themeIcon = themeToggle.querySelector('i');

    const currentTheme = localStorage.getItem('theme') || 'light';
    document.documentElement.setAttribute('data-theme', currentTheme);
    updateThemeIcon(currentTheme);

    themeToggle.addEventListener('click', () => {
        const theme = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem('theme', theme);
        updateThemeIcon(theme);

        if (chartInstance) {
            updateChartTheme();
        }
    });

    function updateThemeIcon(theme) {
        themeIcon.className = theme === 'dark' ? 'fa-solid fa-sun' : 'fa-solid fa-moon';
    }

    function getThemeColors() {
        const style = getComputedStyle(document.documentElement);
        return {
            surfaceContainer: style.getPropertyValue('--surface-container').trim(),
            primary: style.getPropertyValue('--primary').trim(),
            secondary: style.getPropertyValue('--secondary').trim(),
            inversePrimary: style.getPropertyValue('--on-primary-fixed-variant').trim(),
            gridColor: style.getPropertyValue('--surface-container-high').trim(),
        };
    }

    function updateChartTheme() {
        const c = getThemeColors();
        chartInstance.data.datasets[0].backgroundColor = [
            c.surfaceContainer,
            c.inversePrimary,
            c.primary,
            c.surfaceContainer,
            c.secondary,
        ];
        chartInstance.options.scales.y.grid.color = c.gridColor;
        chartInstance.update();
    }

    // ---- Hero Text Animation ----
    const heroHeading = document.querySelector('.hero h1');
    if (heroHeading) {
        const text = heroHeading.textContent;
        heroHeading.textContent = '';
        let globalIndex = 0;

        text.split(' ').forEach(word => {
            const wordSpan = document.createElement('span');
            wordSpan.style.display = 'inline-block';
            wordSpan.style.whiteSpace = 'nowrap';

            word.split('').forEach(char => {
                const charSpan = document.createElement('span');
                charSpan.textContent = char;
                charSpan.className = 'letter-anim';
                charSpan.style.animationDelay = `${globalIndex * 80}ms`;
                wordSpan.appendChild(charSpan);
                globalIndex++;
            });

            heroHeading.appendChild(wordSpan);
            heroHeading.appendChild(document.createTextNode(' '));
            globalIndex++;
        });
    }

    // ---- Form Elements ----
    const form = document.getElementById('prediction-form');
    const resultEmptyState = document.getElementById('result-empty-state');
    const resultContentState = document.getElementById('result-content-state');
    const predictedCostText = document.getElementById('predicted-cost');
    const monthlyCostText = document.getElementById('monthly-cost');
    const confidenceRangeText = document.getElementById('confidence-range');
    const riskLevelBadge = document.getElementById('risk-level');
    const activeModelBadge = document.getElementById('active-model-badge');
    const riskScorePill = document.getElementById('risk-score-pill');
    const dynamicInsight = document.getElementById('dynamic-insight');
    const whatIfSection = document.getElementById('what-if-section');
    const whatIfList = document.getElementById('what-if-list');
    const consensusGrid = document.getElementById('model-consensus-grid');
    const formError = document.getElementById('form-error');
    const errorText = document.getElementById('form-error-text');
    const submitBtn = document.getElementById('submit-btn');
    const btnSpan = submitBtn.querySelector('span');
    const btnIcon = submitBtn.querySelector('i');

    let chartInstance = null;

    function formatINR(value) {
        return `₹${Math.round(value).toLocaleString('en-IN')}`;
    }

    // Handle toggle buttons logic
    const toggles = document.querySelectorAll('.toggle-btn');
    toggles.forEach(btn => {
        btn.addEventListener('click', (e) => {
            const parent = e.target.closest('.toggle-group');
            parent.querySelectorAll('.toggle-btn').forEach(b => b.classList.remove('active'));
            e.target.classList.add('active');

            const hiddenInput = parent.nextElementSibling;
            if (hiddenInput && hiddenInput.tagName === 'INPUT') {
                hiddenInput.value = e.target.getAttribute('data-value');
                hiddenInput.classList.remove('error-input');
                formError.classList.add('hidden');
            }
        });
    });

    const inputsToValidate = form.querySelectorAll('input[type="number"], select, input[type="hidden"]');

    function clearErrors() {
        formError.classList.add('hidden');
        inputsToValidate.forEach(input => {
            input.classList.remove('error-input');
            if (input.type === 'hidden') {
                input.previousElementSibling.style.border = 'none';
            }
        });
    }

    function setError(inputElement) {
        if (inputElement.type === 'hidden') {
            inputElement.previousElementSibling.style.border = '1px solid #ef4444';
            inputElement.previousElementSibling.style.borderRadius = '6px';
        } else {
            inputElement.classList.add('error-input');
        }
    }

    function renderChart(predictedCost, cohort) {
        const ctx = document.getElementById('analysisChart').getContext('2d');
        if (chartInstance) {
            chartInstance.destroy();
        }

        const c = getThemeColors();
        const nationalAvg = cohort?.national_avg ?? 18500;
        const regionalAvg = cohort?.regional_cohort_avg ?? nationalAvg;
        const ageAvg = cohort?.age_cohort_avg ?? nationalAvg;
        const nonSmokerAvg = cohort?.non_smoker_avg ?? nationalAvg;

        chartInstance = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['National Avg', 'Regional Avg', 'Age Cohort', 'Non-Smoker', 'Your Estimate'],
                datasets: [{
                    label: 'Annual Premium (₹)',
                    data: [nationalAvg, regionalAvg, ageAvg, nonSmokerAvg, predictedCost],
                    backgroundColor: [
                        c.surfaceContainer,
                        c.inversePrimary,
                        c.primary,
                        c.surfaceContainer,
                        c.secondary,
                    ],
                    borderRadius: 6,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (context) => {
                                let label = context.dataset.label || '';
                                if (label) label += ': ';
                                if (context.parsed.y !== null) {
                                    label += new Intl.NumberFormat('en-IN', {
                                        style: 'currency',
                                        currency: 'INR',
                                        maximumFractionDigits: 0,
                                    }).format(context.parsed.y);
                                }
                                return label;
                            },
                        },
                    },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        grid: { color: c.gridColor },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
            },
        });
    }

    function renderWhatIf(insights) {
        whatIfList.innerHTML = '';
        if (!insights || insights.length === 0) {
            whatIfSection.classList.add('hidden');
            return;
        }
        whatIfSection.classList.remove('hidden');
        insights.forEach(item => {
            const row = document.createElement('div');
            row.className = 'what-if-item';
            row.innerHTML = `
                <span>${item.action}</span>
                <span class="what-if-savings">-${formatINR(item.annual_savings)}/yr (${item.savings_pct}%)</span>
            `;
            whatIfList.appendChild(row);
        });
    }

    function renderConsensus(allPredictions, activeModel) {
        consensusGrid.innerHTML = '';
        if (!allPredictions) return;
        Object.entries(allPredictions).forEach(([name, value]) => {
            const chip = document.createElement('div');
            chip.className = `consensus-chip${name === activeModel ? ' active-model' : ''}`;
            chip.innerHTML = `
                <span>${name}</span>
                <strong>${formatINR(value)}</strong>
            `;
            consensusGrid.appendChild(chip);
        });
    }

    async function loadTelemetry() {
        const subtitle = document.getElementById('telemetry-subtitle');
        const tbody = document.getElementById('metrics-table-body');
        const impList = document.getElementById('feature-importance-list');
        const callout = document.getElementById('classic-callout');

        try {
            const res = await fetch(`${API_BASE}/metrics`);
            if (!res.ok) throw new Error('Metrics endpoint unavailable');
            const data = await res.json();
            telemetryLoaded = true;

            const act = data.actuarial_dataset;
            const classic = data.classic_dataset;
            if (!act) return;

            subtitle.textContent =
                `Evaluated on ${act.rows.toLocaleString()} actuarial records (${act.features.length} inputs + engineered interactions). ` +
                `Production model: ${act.best_model} | 80% interval coverage: ${act.interval_80_coverage_pct}%.`;

            if (classic?.original_baseline && classic?.models?.StackingEnsemble) {
                const origR2 = classic.original_baseline.test.r2;
                const stackR2 = classic.models.StackingEnsemble.test.r2;
                callout.classList.remove('hidden');
                callout.innerHTML =
                    `<strong>Classic Dataset Upgrade (insurance.csv):</strong> Original RandomForest Test R² <code>${origR2.toFixed(4)}</code> ` +
                    `→ Engineered StackingEnsemble Test R² <code>${stackR2.toFixed(4)}</code> ` +
                    `(MAE ${classic.original_baseline.test.mae.toFixed(0)} → ${classic.models.StackingEnsemble.test.mae.toFixed(0)}).`;
            }

            const ordered = Object.entries(act.models).sort(
                (a, b) => b[1].test.r2 - a[1].test.r2
            );
            tbody.innerHTML = '';
            ordered.forEach(([name, entry]) => {
                const t = entry.test;
                const tr = document.createElement('tr');
                if (name === act.best_model) tr.className = 'best-row';
                tr.innerHTML = `
                    <td>${name}${name === act.best_model ? ' ★' : ''}</td>
                    <td>${t.r2.toFixed(4)}</td>
                    <td>${t.adjusted_r2.toFixed(4)}</td>
                    <td>${entry.cv_r2_mean.toFixed(4)}</td>
                    <td>₹${t.mae.toLocaleString('en-IN')}</td>
                    <td>₹${t.rmse.toLocaleString('en-IN')}</td>
                    <td>${t.mape_pct.toFixed(2)}%</td>
                    <td>${t.within_15pct_acc.toFixed(1)}%</td>
                    <td>${t.risk_tier_acc_pct.toFixed(1)}%</td>
                `;
                tbody.appendChild(tr);
            });

            impList.innerHTML = '';
            const maxImp = Math.max(...act.feature_importances.map(f => f.importance_pct), 1);
            act.feature_importances.slice(0, 8).forEach(item => {
                const widthPct = Math.max((item.importance_pct / maxImp) * 100, 3);
                const row = document.createElement('div');
                row.className = 'importance-row';
                const label = item.feature.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
                row.innerHTML = `
                    <div class="importance-meta">
                        <span>${label}</span>
                        <strong>${item.importance_pct.toFixed(1)}%</strong>
                    </div>
                    <div class="importance-bar-bg">
                        <div class="importance-bar-fill" style="width: ${widthPct}%"></div>
                    </div>
                `;
                impList.appendChild(row);
            });
        } catch (err) {
            console.warn('Could not load telemetry:', err);
            subtitle.textContent = 'Start the Flask API (python app.py) to load live model evaluation metrics.';
        }
    }

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        clearErrors();

        const ageInput = document.getElementById('age');
        const sexInput = document.getElementById('sex');
        const bmiInput = document.getElementById('bmi');
        const childrenInput = document.getElementById('children');
        const smokerInput = document.getElementById('smoker');
        const regionInput = document.getElementById('region');
        const chronicInput = document.getElementById('chronic_condition');
        const exerciseInput = document.getElementById('exercise_frequency');
        const tierInput = document.getElementById('coverage_tier');
        const alcoholInput = document.getElementById('alcohol_consumption');
        const familyInput = document.getElementById('family_history');
        const modelInput = document.getElementById('model_name');

        let isValid = true;
        [ageInput, sexInput, bmiInput, childrenInput, smokerInput, regionInput].forEach(el => {
            if (!el.value) {
                isValid = false;
                setError(el);
            }
        });

        if (!isValid) {
            errorText.textContent = 'Please fill out all required fields.';
            formError.classList.remove('hidden');
            return;
        }

        const age = parseFloat(ageInput.value);
        const bmi = parseFloat(bmiInput.value);
        const children = parseInt(childrenInput.value, 10);

        if (isNaN(age) || age < 0 || age > 120 || isNaN(bmi) || bmi < 10 || bmi > 70 || isNaN(children) || children < 0) {
            if (isNaN(age) || age < 0 || age > 120) setError(ageInput);
            if (isNaN(bmi) || bmi < 10 || bmi > 70) setError(bmiInput);
            if (isNaN(children) || children < 0) setError(childrenInput);

            errorText.textContent = 'Please enter valid numbers (Age 0-120, BMI 10-70).';
            formError.classList.remove('hidden');
            return;
        }

        const formData = {
            age,
            sex: sexInput.value,
            bmi,
            children,
            smoker: smokerInput.value,
            region: regionInput.value,
            chronic_condition: chronicInput.value,
            exercise_frequency: exerciseInput.value,
            coverage_tier: tierInput.value,
            alcohol_consumption: alcoholInput.value,
            family_history: familyInput.value,
            model_name: modelInput.value,
        };

        try {
            submitBtn.classList.add('loading');
            btnSpan.textContent = 'Analyzing...';
            btnIcon.className = 'fa-solid fa-spinner fa-spin';
            submitBtn.disabled = true;

            const response = await fetch(`${API_BASE}/predict`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(formData),
            });

            const result = await response.json();
            if (!response.ok) {
                throw new Error(result.error || 'API Request Failed');
            }

            const cost = result.predicted_cost;
            predictedCostText.textContent = formatINR(cost);
            monthlyCostText.textContent = `${formatINR(result.monthly_cost)}/mo`;
            if (result.confidence_interval) {
                confidenceRangeText.textContent =
                    `${formatINR(result.confidence_interval.lower)} – ${formatINR(result.confidence_interval.upper)}`;
            }

            const r2Display = result.model_r2 ? ` (R² ${result.model_r2.toFixed(4)})` : '';
            activeModelBadge.textContent = `${result.model_used}${r2Display}`;
            riskScorePill.textContent = `Risk Score: ${result.risk_score}/100`;

            riskLevelBadge.className = 'risk-badge';
            if (result.risk_level === 'Low Risk') {
                riskLevelBadge.textContent = 'Low Risk';
                riskLevelBadge.classList.add('risk-low');
            } else if (result.risk_level === 'Medium Risk') {
                riskLevelBadge.textContent = 'Medium Risk';
                riskLevelBadge.classList.add('risk-med');
            } else {
                riskLevelBadge.textContent = 'High Risk';
                riskLevelBadge.classList.add('risk-high');
            }

            if (result.summary_insight) {
                dynamicInsight.textContent = result.summary_insight;
            }

            const stepper = document.querySelector('.stepper');
            if (stepper) stepper.classList.add('completed');
            document.getElementById('step-2').classList.remove('inactive');
            document.getElementById('step-2').classList.add('active');

            resultEmptyState.classList.add('hidden');
            resultContentState.classList.remove('hidden');

            renderChart(cost, result.cohort_comparison);
            renderWhatIf(result.what_if_insights);
            renderConsensus(result.all_model_predictions, result.model_used);
        } catch (error) {
            console.error('Error fetching prediction:', error);
            errorText.textContent = error.message || 'An error occurred while connecting to the server. Make sure API is running.';
            formError.classList.remove('hidden');
        } finally {
            submitBtn.classList.remove('loading');
            btnSpan.textContent = 'Analyze & Predict';
            btnIcon.className = 'fa-solid fa-arrow-trend-up';
            submitBtn.disabled = false;
        }
    });

    inputsToValidate.forEach(input => {
        if (input.type !== 'hidden') {
            input.addEventListener('input', () => {
                input.classList.remove('error-input');
                if (form.querySelectorAll('.error-input').length === 0) {
                    formError.classList.add('hidden');
                }
            });

            input.addEventListener('change', () => {
                input.classList.remove('error-input');
                if (form.querySelectorAll('.error-input').length === 0) {
                    formError.classList.add('hidden');
                }
            });
        }
    });
});

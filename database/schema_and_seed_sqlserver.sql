-- MediSave Silver — Microsoft SQL Server 3NF Schema & Seed Script
IF NOT EXISTS (SELECT * FROM sys.databases WHERE name = 'MediSave_Silver')
BEGIN
    CREATE DATABASE MediSave_Silver;
END
GO
USE MediSave_Silver;
GO

IF OBJECT_ID('dbo.disbursement_votes', 'U') IS NOT NULL DROP TABLE dbo.disbursement_votes;
IF OBJECT_ID('dbo.disbursement_requests', 'U') IS NOT NULL DROP TABLE dbo.disbursement_requests;
IF OBJECT_ID('dbo.family_pool_transactions', 'U') IS NOT NULL DROP TABLE dbo.family_pool_transactions;
IF OBJECT_ID('dbo.data_consents', 'U') IS NOT NULL DROP TABLE dbo.data_consents;
IF OBJECT_ID('dbo.platform_orders', 'U') IS NOT NULL DROP TABLE dbo.platform_orders;
IF OBJECT_ID('dbo.plan_clauses', 'U') IS NOT NULL DROP TABLE dbo.plan_clauses;
IF OBJECT_ID('dbo.insurance_plans', 'U') IS NOT NULL DROP TABLE dbo.insurance_plans;
IF OBJECT_ID('dbo.family_members', 'U') IS NOT NULL DROP TABLE dbo.family_members;
IF OBJECT_ID('dbo.risk_benchmarks', 'U') IS NOT NULL DROP TABLE dbo.risk_benchmarks;
IF OBJECT_ID('dbo.family_profiles', 'U') IS NOT NULL DROP TABLE dbo.family_profiles;
IF OBJECT_ID('dbo.ai_chat_logs', 'U') IS NOT NULL DROP TABLE dbo.ai_chat_logs;
GO

CREATE TABLE dbo.family_profiles (
    id INT IDENTITY(1,1) PRIMARY KEY,
    parent_name NVARCHAR(120) NOT NULL,
    age INT NOT NULL,
    medical_condition NVARCHAR(80) NOT NULL,
    bmi FLOAT NOT NULL,
    bhyt_level NVARCHAR(40) NOT NULL,
    bhyt_deduction_rate FLOAT NOT NULL,
    subscription_tier VARCHAR(40) NOT NULL DEFAULT 'Free',
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE dbo.risk_benchmarks (
    id INT IDENTITY(1,1) PRIMARY KEY,
    age_group VARCHAR(30) NOT NULL,
    condition_name NVARCHAR(80) NOT NULL,
    avg_bmi FLOAT NOT NULL,
    k_age FLOAT NOT NULL,
    k_disease FLOAT NOT NULL,
    expected_annual_cost_vnd BIGINT NOT NULL,
    sample_size INT NOT NULL,
    source_dataset NVARCHAR(120) NOT NULL
);
CREATE TABLE dbo.insurance_plans (
    id INT IDENTITY(1,1) PRIMARY KEY,
    plan_code VARCHAR(40) NOT NULL UNIQUE,
    provider NVARCHAR(80) NOT NULL,
    plan_name NVARCHAR(160) NOT NULL,
    tier NVARCHAR(60) NOT NULL,
    annual_premium_vnd BIGINT NOT NULL,
    annual_limit_vnd BIGINT NOT NULL,
    inpatient_daily_limit_vnd BIGINT NOT NULL,
    outpatient_limit_vnd BIGINT NOT NULL DEFAULT 0,
    waiting_days_normal INT NOT NULL DEFAULT 30,
    waiting_days_preexisting INT NOT NULL DEFAULT 365,
    copay_percent FLOAT NOT NULL DEFAULT 20.0,
    public_hospital_copay_percent FLOAT NOT NULL DEFAULT 0.0,
    min_age INT NOT NULL DEFAULT 50,
    max_age INT NOT NULL DEFAULT 75,
    suitable_conditions NVARCHAR(MAX) NOT NULL,
    exclusions_summary NVARCHAR(MAX) NOT NULL,
    commission_rate FLOAT NOT NULL DEFAULT 0.20
);
CREATE TABLE dbo.plan_clauses (
    id INT IDENTITY(1,1) PRIMARY KEY,
    plan_id INT NOT NULL FOREIGN KEY REFERENCES dbo.insurance_plans(id) ON DELETE CASCADE,
    clause_code NVARCHAR(60) NOT NULL,
    topic NVARCHAR(80) NOT NULL,
    title NVARCHAR(200) NOT NULL,
    content NVARCHAR(MAX) NOT NULL
);
CREATE TABLE dbo.family_members (
    id INT IDENTITY(1,1) PRIMARY KEY,
    member_code VARCHAR(40) NOT NULL UNIQUE,
    full_name NVARCHAR(120) NOT NULL,
    role NVARCHAR(80) NOT NULL,
    share_target_pct FLOAT NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE dbo.family_pool_transactions (
    id INT IDENTITY(1,1) PRIMARY KEY,
    block_index INT NOT NULL UNIQUE,
    tx_hash VARCHAR(80) NOT NULL UNIQUE,
    prev_hash VARCHAR(80) NOT NULL,
    record_hash VARCHAR(80) NOT NULL UNIQUE,
    member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    actor_name NVARCHAR(120) NOT NULL,
    tx_type VARCHAR(20) NOT NULL,
    amount_vnd BIGINT NOT NULL,
    note NVARCHAR(255) NOT NULL,
    payment_method NVARCHAR(60) NOT NULL,
    tx_timestamp VARCHAR(32) NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE dbo.disbursement_requests (
    id INT IDENTITY(1,1) PRIMARY KEY,
    request_code VARCHAR(40) NOT NULL UNIQUE,
    requester_name NVARCHAR(120) NOT NULL,
    hospital_name NVARCHAR(160) NOT NULL,
    reason NVARCHAR(255) NOT NULL,
    amount_vnd BIGINT NOT NULL,
    required_approvals INT NOT NULL DEFAULT 2,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    tx_hash VARCHAR(80) NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    disbursed_at DATETIME2 NULL
);
CREATE TABLE dbo.disbursement_votes (
    id INT IDENTITY(1,1) PRIMARY KEY,
    request_id INT NOT NULL FOREIGN KEY REFERENCES dbo.disbursement_requests(id) ON DELETE CASCADE,
    voter_member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    voter_name NVARCHAR(120) NOT NULL,
    decision VARCHAR(16) NOT NULL,
    signature_hash VARCHAR(80) NOT NULL,
    voted_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_disbursement_vote_member UNIQUE(request_id, voter_name)
);
CREATE TABLE dbo.data_consents (
    id INT IDENTITY(1,1) PRIMARY KEY,
    member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    member_name NVARCHAR(120) NOT NULL UNIQUE,
    role NVARCHAR(80) NOT NULL,
    can_view_health_records BIT NOT NULL DEFAULT 1,
    can_view_pool_balance BIT NOT NULL DEFAULT 1,
    can_request_disbursement BIT NOT NULL DEFAULT 1,
    consent_law_ref NVARCHAR(120) NOT NULL DEFAULT N'Luật BVDLCN 91/2025/QH15',
    updated_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE dbo.platform_orders (
    id INT IDENTITY(1,1) PRIMARY KEY,
    order_code VARCHAR(40) NOT NULL UNIQUE,
    order_type VARCHAR(40) NOT NULL,
    plan_id INT NULL FOREIGN KEY REFERENCES dbo.insurance_plans(id),
    item_name NVARCHAR(180) NOT NULL,
    buyer_name NVARCHAR(120) NOT NULL,
    gross_amount_vnd BIGINT NOT NULL,
    platform_revenue_vnd BIGINT NOT NULL,
    partner_amount_vnd BIGINT NOT NULL DEFAULT 0,
    commission_rate FLOAT NOT NULL DEFAULT 0.20,
    status VARCHAR(24) NOT NULL DEFAULT 'COMPLETED',
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE TABLE dbo.ai_chat_logs (
    id INT IDENTITY(1,1) PRIMARY KEY,
    session_id VARCHAR(64) NOT NULL,
    user_query NVARCHAR(MAX) NOT NULL,
    intent VARCHAR(60) NOT NULL,
    tools_called NVARCHAR(255) NOT NULL,
    response_summary NVARCHAR(MAX) NOT NULL,
    mode VARCHAR(32) NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);
GO

-- Seed 6 Vietnamese Insurance Plans
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('BV_AG_GOLD', N'Bảo Việt', N'Bảo Việt An Gia — Gói Vàng', N'Toàn diện', 4200000, 200000000, 2000000, 10000000, 30, 365, 20.0, 0.0, 18, 70, N'["Không bệnh nền", "Cao huyết áp", "Xương khớp"]', N'Loại trừ bệnh có sẵn trong 365 ngày đầu, bệnh bẩm sinh, rối loạn tâm thần, thẩm mỹ, thực phẩm chức năng.', 0.2);
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('PVI_CARE_SILVER', N'PVI', N'PVI Care — Chương trình Bạc', N'Cân bằng', 3150000, 150000000, 1500000, 6000000, 30, 365, 20.0, 20.0, 18, 75, N'["Không bệnh nền", "Hô hấp", "Cao huyết áp"]', N'Loại trừ suy thận mạn chạy thận nhân tạo, ung thư phát sinh trước hoặc trong 90 ngày đầu, bệnh có sẵn trong 365 ngày đầu, tâm thần, tự gây thương tích.', 0.2);
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('PTI_VUNG_TAM', N'PTI', N'PTI Vững Tâm — An Khang Vi Mô', N'Vi mô Tiết kiệm', 1850000, 80000000, 1000000, 3000000, 30, 365, 10.0, 10.0, 45, 75, N'["Không bệnh nền", "Cao huyết áp", "Xương khớp", "Hô hấp", "Tiểu đường"]', N'Loại trừ khám sức khỏe tổng quát không có chẩn đoán bệnh, cấy ghép nội tạng, điều trị thử nghiệm, biến chứng bệnh có sẵn năm đầu.', 0.2);
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('BV_TAM_AN', N'Bảo Việt', N'Bảo Việt Tâm An — Trợ cấp Nằm viện Vi mô', N'Trợ cấp Vi mô', 1200000, 60000000, 800000, 0, 30, 365, 0.0, 0.0, 50, 75, N'["Không bệnh nền", "Cao huyết áp", "Tiểu đường", "Tim mạch", "Xương khớp", "Hô hấp"]', N'Chỉ chi trả nằm viện nội trú từ 24h trở lên; loại trừ điều trị ngoại trú, bệnh có sẵn 365 ngày đầu, phục hồi chức năng không nằm viện.', 0.2);
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('PVI_SENIOR_SHIELD', N'PVI', N'PVI Senior Shield — Bảo vệ Bệnh nền Chuyên sâu', N'Chuyên sâu Bệnh nền', 4950000, 250000000, 2500000, 12000000, 30, 180, 15.0, 10.0, 50, 75, N'["Tim mạch", "Tiểu đường", "Cao huyết áp"]', N'Loại trừ suy tim độ IV giai đoạn cuối đã có chỉ định trước khi tham gia, thẩm mỹ, nghiện chất kích thích, chi phí không thuộc chỉ định bác sĩ.', 0.2);
INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES ('PTI_BAC_VANG', N'PTI', N'PTI Bạc Vàng — Bảo vệ Toàn diện Cao tuổi', N'Cao cấp', 5800000, 350000000, 3000000, 15000000, 30, 365, 10.0, 0.0, 50, 72, N'["Không bệnh nền", "Cao huyết áp", "Tim mạch", "Tiểu đường", "Xương khớp", "Hô hấp"]', N'Loại trừ bệnh bẩm sinh, phẫu thuật thẩm mỹ, chi phí điều trị tại nước ngoài ngoài lãnh thổ Việt Nam, bệnh có sẵn 365 ngày đầu.', 0.2);

-- Seed Risk Benchmarks
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Cao huyết áp', 25.02, 1.151, 1.38, 25386333, 90, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Hô hấp', 25.13, 1.14, 1.539, 27883176, 85, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Không bệnh nền', 24.91, 1.157, 1.0, 18580000, 111, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Tim mạch', 24.77, 1.15, 2.116, 38871515, 99, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Tiểu đường', 24.59, 1.168, 1.723, 32098182, 121, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('50-59', N'Xương khớp', 24.03, 1.157, 1.461, 26884386, 114, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Cao huyết áp', 25.07, 1.549, 1.38, 34096591, 88, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Hô hấp', 24.59, 1.582, 1.539, 39013750, 96, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Không bệnh nền', 24.9, 1.553, 1.0, 24760000, 84, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Tim mạch', 24.25, 1.563, 2.116, 52776022, 93, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Tiểu đường', 24.49, 1.56, 1.723, 42656602, 103, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('60-69', N'Xương khớp', 24.75, 1.569, 1.461, 36367849, 93, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Cao huyết áp', 25.9, 1.938, 1.38, 43249123, 57, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Hô hấp', 23.76, 1.956, 1.539, 47594706, 51, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Không bệnh nền', 24.47, 1.948, 1.0, 31308136, 59, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Tim mạch', 25.13, 1.939, 2.116, 66576538, 52, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Tiểu đường', 24.11, 1.929, 1.723, 52114909, 55, N'kaggle_csv_real_localized');
INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES ('70-75', N'Xương khớp', 25.14, 1.943, 1.461, 45375714, 49, N'kaggle_csv_real_localized');

-- Seed 15 Blockchain SHA-256 Family Pool Transactions
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (1, '0x8068a91e9d81d70e57e93a6506fb144a1935b39b', '0000000000000000000000000000000000000000000000000000000000000000', '4274303ba4f16fd9f9f3d5bea0ad64f80da641a1f4a75fbed8c0208ebd8b2f86', N'Con trai cả (Minh Tuấn)', 'CONTRIBUTE', 2500000, N'Góp quỹ khởi tạo tháng 08/2026', N'VietQR', '2026-08-05T10:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (2, '0xed094787b79e34fd2cba313a0cd4c19d4d1e4070', '4274303ba4f16fd9f9f3d5bea0ad64f80da641a1f4a75fbed8c0208ebd8b2f86', '088068e26f50734c5365ed43fdb9b8c8a1a0e839d59b92490079468f62dbdd28', N'Con gái thứ (Thảo Vy)', 'CONTRIBUTE', 2000000, N'Góp quỹ khởi tạo tháng 08/2026', N'VietQR', '2026-08-13T11:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (3, '0x1ee0f324a4e056f787bb02b72d94f305ed5e9221', '088068e26f50734c5365ed43fdb9b8c8a1a0e839d59b92490079468f62dbdd28', 'cd8473650c2f2a6d561984e90d1f337d54937270a44c4f78b887b345971311cd', N'Con út (Hoàng Nam)', 'CONTRIBUTE', 1500000, N'Góp quỹ khởi tạo tháng 08/2026', N'VietQR', '2026-08-21T12:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (4, '0x5580c548422586aaf1e5c47efb51a73545459bd5', 'cd8473650c2f2a6d561984e90d1f337d54937270a44c4f78b887b345971311cd', 'ab3453eeb2a048d41298b271b2dbe61c45351548157c59e75ef98b4ab3190a55', N'Con trai cả (Minh Tuấn)', 'CONTRIBUTE', 2500000, N'Định kỳ tháng 09/2026 chăm sóc Bố', N'VietQR', '2026-08-29T13:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (5, '0x37ba19417bdac21d2ccbab43a4170eed49bedb69', 'ab3453eeb2a048d41298b271b2dbe61c45351548157c59e75ef98b4ab3190a55', '8cb78317fe469fbaf0637a086c3f29659e52fb1013a0a60b3ee1ca087ccb934e', N'Con gái thứ (Thảo Vy)', 'CONTRIBUTE', 2000000, N'Định kỳ tháng 09/2026 chăm sóc Bố', N'VietQR', '2026-09-06T09:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (6, '0xe09ffdd633653f0578247597a6d6017e37bfcbdc', '8cb78317fe469fbaf0637a086c3f29659e52fb1013a0a60b3ee1ca087ccb934e', '3b2a14bd691f8cfde5da2f7c16d3ff673e07192d60f799e94fb91b268c0bc1c7', N'Con út (Hoàng Nam)', 'CONTRIBUTE', 1500000, N'Định kỳ tháng 09/2026 chăm sóc Bố', N'VietQR', '2026-09-14T10:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (7, '0x2783d48c99afe3a08956726967e4d3832368bb52', '3b2a14bd691f8cfde5da2f7c16d3ff673e07192d60f799e94fb91b268c0bc1c7', 'ae94b1a126798ef2184e302d6f573e008686af623370597dda52727cdda2bb55', N'Con trai cả (Minh Tuấn)', 'CONTRIBUTE', 2500000, N'Định kỳ tháng 10/2026 dự phòng thuốc huyết áp', N'VietQR', '2026-09-22T11:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (8, '0x9e2a8dc51e2cbb57d3030c5890f6f08177c3283f', 'ae94b1a126798ef2184e302d6f573e008686af623370597dda52727cdda2bb55', 'c643daea21c779266cd9b447c12b76bcbe942ba7d446cba56f8fd82f5c5c237b', N'Con gái thứ (Thảo Vy)', 'CONTRIBUTE', 1800000, N'Định kỳ tháng 10/2026 dự phòng thuốc huyết áp', N'VietQR', '2026-09-30T12:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (9, '0x313508a6bd523c78958a0f17f4070117da245d54', 'c643daea21c779266cd9b447c12b76bcbe942ba7d446cba56f8fd82f5c5c237b', 'dc5c5179f2ce2f15f3272d6671d49e18b8359d355bf3c0d2be509bb798d30613', N'Con út (Hoàng Nam)', 'CONTRIBUTE', 1200000, N'Định kỳ tháng 10/2026 dự phòng thuốc huyết áp', N'VietQR', '2026-10-08T13:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (10, '0x24c3309301372733382901edf447affcb1e2e5cb', 'dc5c5179f2ce2f15f3272d6671d49e18b8359d355bf3c0d2be509bb798d30613', '858b8bc872cbade2921a2ee0474b8c4a64e1705f8184e10e78d0052800acedb3', N'Con trai cả (Minh Tuấn)', 'CONTRIBUTE', 2500000, N'Định kỳ tháng 11/2026 + bổ sung xét nghiệm', N'VietQR', '2026-10-16T09:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (11, '0xc07c6735a16490b1eb4031d77a3aab80ee5145b3', '858b8bc872cbade2921a2ee0474b8c4a64e1705f8184e10e78d0052800acedb3', 'ce14f765cd47dde472b704eec1fe304a27a9b15804f7cdce810ede07677f4b05', N'Con gái thứ (Thảo Vy)', 'CONTRIBUTE', 2000000, N'Định kỳ tháng 11/2026 + bổ sung xét nghiệm', N'VietQR', '2026-10-24T10:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (12, '0x2e0c18547bcdeb484759d875bca085bccaee47f7', 'ce14f765cd47dde472b704eec1fe304a27a9b15804f7cdce810ede07677f4b05', 'e90eaa152ffd277a44695055dc038f38b38c331292c3e14a9f8fff26f92198ab', N'Con út (Hoàng Nam)', 'CONTRIBUTE', 1500000, N'Định kỳ tháng 11/2026 + bổ sung xét nghiệm', N'VietQR', '2026-11-01T11:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (13, '0x9136fb5d99253222b1fa8647bdf036abe6230310', 'e90eaa152ffd277a44695055dc038f38b38c331292c3e14a9f8fff26f92198ab', 'ee70020d45e971a27f335a242a6e177aacdf0b8c3003ab8f86751f230299eabe', N'Con trai cả (Minh Tuấn)', 'CONTRIBUTE', 2000000, N'Định kỳ tháng 12/2026 Quỹ MediSave', N'VietQR', '2026-11-09T12:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (14, '0x85fdec8b6c8aa5dfdb7c765eaee008f9cf4d597e', 'ee70020d45e971a27f335a242a6e177aacdf0b8c3003ab8f86751f230299eabe', 'ec4993da5f3d6345ce050cb149a228c221926314fe53829b34f31f655fc5c407', N'Con gái thứ (Thảo Vy)', 'CONTRIBUTE', 1700000, N'Định kỳ tháng 12/2026 Quỹ MediSave', N'VietQR', '2026-11-17T13:00:00');
INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES (15, '0x723f0a71e1241019da668227397bc456aa828b44', 'ec4993da5f3d6345ce050cb149a228c221926314fe53829b34f31f655fc5c407', '66f82cee145cb290dfc0b5c67840f9598429e82c4a3a208412215272d7769c72', N'Con út (Hoàng Nam)', 'CONTRIBUTE', 1300000, N'Định kỳ tháng 12/2026 Quỹ MediSave', N'VietQR', '2026-11-25T09:00:00');
GO
# ER-диаграмма базы данных (приложение core)

```mermaid
erDiagram
    core_activitylog {
        bigint id PK
        string action 
        string entity 
        positiveinteger entity_id 
        text details 
        datetime created_at 
    }
    core_group {
        bigint id PK
        string name UK
        string specialty 
        int year 
    }
    core_material {
        bigint id PK
        string title 
        string file 
        string url 
        string review_status 
        text review_note 
        int version 
        datetime created_at 
    }
    core_milestone {
        bigint id PK
        string kind 
        string name 
        date date 
        string status 
        string result 
        text comment 
        datetime created_at 
    }
    core_notification {
        bigint id PK
        text text 
        string link 
        string category 
        bool is_read 
        datetime created_at 
    }
    core_remindersetting {
        bigint id PK
        int days_before 
        bool notify_overdue 
        bool notify_deadline 
        bool notify_status_change 
        bool enabled 
    }
    core_role {
        bigint id PK
        string name UK
        string title 
    }
    core_stage {
        bigint id PK
        string name 
        int order_num 
        int default_days 
    }
    core_stagechange {
        bigint id PK
        string field 
        string old_value 
        string new_value 
        datetime created_at 
    }
    core_stagecomment {
        bigint id PK
        text text 
        datetime created_at 
    }
    core_stagestatus {
        bigint id PK
        string code UK
        string name 
        string color 
    }
    core_topic {
        bigint id PK
        string title 
        text description 
        date approved_date 
        string status 
        text approval_note 
        datetime reviewed_at 
        bool admitted_to_defense 
        string defense_grade 
        datetime defense_datetime 
        string defense_room 
        string defense_commission 
        datetime created_at 
    }
    core_user {
        bigint id PK
        string password 
        datetime last_login 
        bool is_superuser 
        string username UK
        string first_name 
        string last_name 
        string email 
        bool is_staff 
        bool is_active 
        datetime date_joined 
        string full_name 
        bool onboarding_completed 
    }
    core_workstage {
        bigint id PK
        date plan_date 
        date fact_date 
        int progress_percent 
        text comment 
        string material_url 
        datetime updated_at 
    }
    core_user ||--o{ core_activitylog : user
    core_topic ||--o{ core_activitylog : topic
    core_workstage ||--o{ core_material : work_stage
    core_user ||--o{ core_material : uploaded_by
    core_topic ||--o{ core_milestone : topic
    core_user ||--o{ core_notification : user
    core_workstage ||--o{ core_stagechange : work_stage
    core_user ||--o{ core_stagechange : user
    core_workstage ||--o{ core_stagecomment : work_stage
    core_user ||--o{ core_stagecomment : author
    core_user ||--o{ core_topic : student
    core_user ||--o{ core_topic : supervisor
    core_role ||--o{ core_user : role
    core_group ||--o{ core_user : group
    core_topic ||--o{ core_workstage : topic
    core_stage ||--o{ core_workstage : stage
    core_stagestatus ||--o{ core_workstage : status
```

BEGIN;

-- https://github.com/cms-dev/cms/pull/1378
ALTER TYPE public.feedback_level ADD VALUE 'oi_restricted';

-- https://github.com/cms-dev/cms/pull/1391
ALTER TABLE public.contests ADD COLUMN min_submission_interval_grace_period interval;
ALTER TABLE public.contests ADD CONSTRAINT contests_min_submission_interval_grace_period_check CHECK ((min_submission_interval_grace_period > '00:00:00'::interval));

-- https://github.com/cms-dev/cms/pull/1392
ALTER TABLE public.contests ADD COLUMN allow_unofficial_submission_before_analysis_mode boolean NOT NULL DEFAULT false;
ALTER TABLE public.contests ALTER COLUMN allow_unofficial_submission_before_analysis_mode DROP DEFAULT;

-- https://github.com/cms-dev/cms/pull/1393
ALTER TABLE public.submission_results ADD COLUMN scored_at timestamp without time zone;

-- https://github.com/cms-dev/cms/pull/1416
ALTER TABLE ONLY public.participations DROP CONSTRAINT participations_team_id_fkey;
ALTER TABLE ONLY public.participations ADD CONSTRAINT participations_team_id_fkey FOREIGN KEY (team_id) REFERENCES public.teams(id) ON UPDATE CASCADE ON DELETE SET NULL;

-- https://github.com/cms-dev/cms/pull/1419
ALTER TABLE submissions ADD COLUMN opaque_id BIGINT;
UPDATE submissions SET opaque_id = id WHERE opaque_id IS NULL;
ALTER TABLE submissions ADD CONSTRAINT participation_opaque_unique UNIQUE (participation_id, opaque_id);
ALTER TABLE submissions ALTER COLUMN opaque_id SET NOT NULL;

-- https://github.com/cms-dev/cms/pull/1456
ALTER TABLE submission_results ADD COLUMN compilation_sandbox_paths VARCHAR[];
ALTER TABLE submission_results ADD COLUMN compilation_sandbox_digests VARCHAR[];
UPDATE submission_results SET compilation_sandbox_paths = string_to_array(compilation_sandbox, ':');
ALTER TABLE submission_results DROP COLUMN compilation_sandbox;
ALTER TABLE evaluations ADD COLUMN evaluation_sandbox_paths VARCHAR[];
ALTER TABLE evaluations ADD COLUMN evaluation_sandbox_digests VARCHAR[];
UPDATE evaluations SET evaluation_sandbox_paths = string_to_array(evaluation_sandbox, ':');
ALTER TABLE evaluations DROP COLUMN evaluation_sandbox;
ALTER TABLE user_test_results ADD COLUMN compilation_sandbox_paths VARCHAR[];
ALTER TABLE user_test_results ADD COLUMN compilation_sandbox_digests VARCHAR[];
UPDATE user_test_results SET compilation_sandbox_paths = string_to_array(compilation_sandbox, ':');
ALTER TABLE user_test_results DROP COLUMN compilation_sandbox;
ALTER TABLE user_test_results ADD COLUMN evaluation_sandbox_paths VARCHAR[];
ALTER TABLE user_test_results ADD COLUMN evaluation_sandbox_digests VARCHAR[];
UPDATE user_test_results SET evaluation_sandbox_paths = string_to_array(evaluation_sandbox, ':');
ALTER TABLE user_test_results DROP COLUMN evaluation_sandbox;

-- https://github.com/cms-dev/cms/pull/1486
ALTER TABLE public.tasks ADD COLUMN allowed_languages varchar[];

-- https://github.com/cms-dev/cms/pull/1583
DROP TABLE public.printjobs;

-- https://github.com/cms-dev/cms/pull/1642
ALTER TABLE evaluations ADD COLUMN admin_text VARCHAR;

-- https://github.com/cms-dev/cms/pull/1621
CREATE TABLE groups (
    id SERIAL PRIMARY KEY,
    name varchar NOT NULL,
    start timestamp without time zone NOT NULL,
    stop timestamp without time zone NOT NULL,
    analysis_enabled boolean NOT NULL,
    analysis_start timestamp without time zone NOT NULL,
    analysis_stop timestamp without time zone NOT NULL,
    per_user_time interval,
    contest_id integer NOT NULL,
    CONSTRAINT groups_check CHECK ((start <= stop)),
    CONSTRAINT groups_check1 CHECK ((stop <= analysis_start)),
    CONSTRAINT groups_check2 CHECK ((analysis_start <= analysis_stop)),
    CONSTRAINT groups_per_user_time_check CHECK ((per_user_time >= '00:00:00'::interval)),
    UNIQUE (contest_id, name),
    UNIQUE (id, contest_id)
);
-- create one group for each contest, make it the main group, and move all participants into it.
INSERT INTO groups (contest_id, name, start, stop, analysis_enabled, analysis_start, analysis_stop, per_user_time)
    SELECT id, 'default', start, stop, analysis_enabled, analysis_start, analysis_stop, per_user_time FROM contests;
ALTER TABLE contests ADD COLUMN main_group_id INTEGER;
UPDATE contests SET main_group_id = (SELECT id FROM groups WHERE groups.contest_id = contests.id);
ALTER TABLE participations ADD COLUMN group_id INTEGER;
UPDATE participations SET group_id = (SELECT id FROM groups WHERE groups.contest_id = participations.contest_id);
ALTER TABLE participations ALTER COLUMN group_id SET NOT NULL;

CREATE INDEX ix_contests_main_group_id ON contests USING btree (main_group_id);
CREATE INDEX ix_groups_contest_id ON groups USING btree (contest_id);
CREATE INDEX ix_participations_group_id ON participations USING btree (group_id);

ALTER TABLE contests ADD CONSTRAINT fk_contest_main_group_id
    FOREIGN KEY (main_group_id) REFERENCES groups(id) ON UPDATE CASCADE ON DELETE SET NULL;
ALTER TABLE groups ADD CONSTRAINT groups_contest_id_fkey
    FOREIGN KEY (contest_id) REFERENCES contests(id) ON UPDATE CASCADE ON DELETE CASCADE;
ALTER TABLE participations ADD CONSTRAINT participations_group_id_contest_id_fkey
    FOREIGN KEY (group_id, contest_id) REFERENCES groups(id, contest_id);
ALTER TABLE participations ADD CONSTRAINT participations_group_id_fkey
    FOREIGN KEY (group_id) REFERENCES groups(id) ON UPDATE CASCADE ON DELETE CASCADE;

ALTER TABLE contests DROP CONSTRAINT contests_check;
ALTER TABLE contests DROP CONSTRAINT contests_check1;
ALTER TABLE contests DROP CONSTRAINT contests_check2;
ALTER TABLE contests RENAME CONSTRAINT contests_check3 TO contests_check;

ALTER TABLE contests DROP COLUMN start;
ALTER TABLE contests DROP COLUMN stop;
ALTER TABLE contests DROP COLUMN analysis_enabled;
ALTER TABLE contests DROP COLUMN analysis_start;
ALTER TABLE contests DROP COLUMN analysis_stop;

-- https://github.com/cms-dev/cms/pull/1672
ALTER TABLE contests DROP COLUMN per_user_time;

-- https://github.com/cms-dev/cms/pull/1711
-- Rename Communication and Interactive task type compilation parameter from 'stub' to 'grader'
UPDATE datasets
SET task_type_parameters = jsonb_set(task_type_parameters, '{1}', '"grader"')
WHERE task_type IN ('Communication', 'Interactive')
  AND jsonb_array_length(task_type_parameters) >= 2
  AND task_type_parameters->>1 = 'stub';

-- Rename Manager filenames from 'stub.%' to 'grader.%' for Communication and Interactive datasets
UPDATE managers
SET filename = 'grader' || substring(filename from 5)
FROM datasets
WHERE managers.dataset_id = datasets.id
  AND datasets.task_type IN ('Communication', 'Interactive')
  AND managers.filename LIKE 'stub.%';

-- Rename UserTestManager filenames from 'stub.%' to 'grader.%' for Communication and Interactive tasks
UPDATE user_test_managers
SET filename = 'grader' || substring(filename from 5)
WHERE user_test_managers.user_test_id IN (
    SELECT ut.id
    FROM user_tests ut
    JOIN tasks t ON ut.task_id = t.id
    JOIN datasets d ON d.task_id = t.id
    WHERE d.task_type IN ('Communication', 'Interactive')
)
AND user_test_managers.filename LIKE 'stub.%';

-- https://github.com/cms-dev/cms/pull/1731
-- Relaxed time and memory limits for submissions
ALTER TABLE submissions ADD COLUMN override_time_limit double precision;
ALTER TABLE submissions ADD COLUMN override_mem_limit bigint;
ALTER TABLE submissions ADD CONSTRAINT submissions_override_time_limit_check CHECK (override_time_limit > 0);
ALTER TABLE submissions ADD CONSTRAINT submissions_override_mem_limit_check CHECK (override_mem_limit > 0);
ALTER TABLE submissions ADD CONSTRAINT submissions_override_mem_limit_check1 CHECK (MOD(override_mem_limit, 1048576) = 0);

-- Reserved usernames follow the original account across portal renames.
CREATE TABLE portal_names (
    username varchar PRIMARY KEY,
    user_id integer NOT NULL REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    admin_key boolean NOT NULL
);

CREATE TABLE contest_banners (
    contest_id integer PRIMARY KEY REFERENCES contests(id) ON UPDATE CASCADE ON DELETE CASCADE,
    preset integer,
    token varchar(32) UNIQUE,
    image bytea
);

-- MagiCP account images, kept outside portable contest exports.
CREATE TABLE user_banners (
    user_id integer PRIMARY KEY REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    preset integer,
    token varchar(32) UNIQUE,
    image bytea
);

CREATE TABLE user_avatars (
    user_id integer PRIMARY KEY REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    token varchar(32) NOT NULL UNIQUE,
    image bytea NOT NULL
);

-- Public fields are optional and kept apart from registration data.
CREATE TABLE user_profiles (
    user_id integer PRIMARY KEY REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    bio varchar(500),
    github varchar(50),
    instagram varchar(50),
    olinfo varchar(50),
    youtube varchar(50),
    codeforces varchar(50),
    discord varchar(50)
);

-- MagiCP practice copies survive removal of their original contest tasks.
CREATE TABLE training_problems (
    task_id integer PRIMARY KEY REFERENCES tasks(id) ON UPDATE CASCADE ON DELETE CASCADE,
    source_task_id integer UNIQUE REFERENCES tasks(id) ON UPDATE CASCADE ON DELETE SET NULL
);
CREATE TABLE training_tags (
    task_id integer REFERENCES training_problems(task_id) ON UPDATE CASCADE ON DELETE CASCADE,
    tag varchar(32) NOT NULL,
    PRIMARY KEY (task_id, tag)
);

CREATE TABLE tournaments (
    contest_id integer PRIMARY KEY REFERENCES contests(id) ON DELETE CASCADE,
    team_size integer NOT NULL
);
CREATE TABLE contest_applications (
    id serial PRIMARY KEY,
    contest_id integer NOT NULL REFERENCES contests(id) ON DELETE CASCADE,
    captain_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    team_name varchar(48),
    affiliation_id integer REFERENCES teams(id) ON DELETE SET NULL,
    approved boolean NOT NULL,
    UNIQUE (contest_id, captain_id),
    UNIQUE (contest_id, team_name)
);
CREATE TABLE contest_roster (
    application_id integer REFERENCES contest_applications(id) ON DELETE CASCADE,
    user_id integer REFERENCES users(id) ON DELETE CASCADE,
    confirmed boolean NOT NULL,
    seen boolean NOT NULL,
    PRIMARY KEY (application_id, user_id)
);
CREATE INDEX ix_contest_roster_user_id ON contest_roster (user_id);
CREATE TABLE friendships (
    first_id integer REFERENCES users(id) ON DELETE CASCADE,
    second_id integer REFERENCES users(id) ON DELETE CASCADE,
    sender_id integer NOT NULL,
    accepted boolean NOT NULL,
    PRIMARY KEY (first_id, second_id)
);
CREATE TABLE contest_medals (
    participation_id integer PRIMARY KEY REFERENCES participations(id) ON DELETE CASCADE,
    medal varchar(12) NOT NULL
);

COMMIT;

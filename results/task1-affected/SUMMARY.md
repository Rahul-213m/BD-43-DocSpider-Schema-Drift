# Task 1: affected-task detection, before and after

The old detector treated every field path in a pipeline as a path on the
pipeline's head collection. The new one (`scripts/affected.py`) resolves
each path to the collection it actually belongs to, through `$lookup`
aliases, nested lookups, `$unwind`, `$group` and computed output names.

| measure | value |
| --- | ---: |
| tasks_scored | 4554 |
| affected_old | 1653 |
| affected_new | 1535 |
| gained | 22 |
| lost | 140 |
| gained_by_op | {'renest': 11, 'retype': 4, 'rename': 2, 'remove': 5} |
| lost_by_op | {'rename': 24, 'remove': 15, 'renest': 21, 'retype': 80} |
| gained_were_biting | 18 |
| lost_were_biting | 2 |
| databases_touched | 45 |
| recomputed_from_same_verdicts | {'affected': 1535, 'biting': 1153, 'stale_pub': {'n': 1535, 'same': 389, 'diff': 1140, 'hard': 6, 'acc': 0.2534201954397394}, 'stale_ours': {'n': 1535, 'same': 382, 'diff': 1147, 'hard': 6, 'acc': 0.2488599348534202}, 'aware_pub': {'n': 1535, 'same': 1178, 'diff': 344, 'hard': 13, 'acc': 0.7674267100977199}, 'aware_ours': {'n': 1535, 'same': 1175, 'diff': 347, 'hard': 13, 'acc': 0.7654723127035831}, 'biting_stale_ours': {'n': 1153, 'same': 0, 'diff': 1147, 'hard': 6, 'acc': 0.0}} |

## Affected-set figures, recomputed with the corrected membership

The per-task verdicts were produced by real runs and do not change; only
which tasks count as affected changes. These are recomputed from the same
verdicts, not re-executed. out/tasks.json still carries the old flags.

| set | n | stale (published) | stale (ours) | aware (published) | aware (ours) |
| --- | ---: | ---: | ---: | ---: | ---: |
| affected | 1535 | 25.34% | 24.89% | 76.74% | 76.55% |

Biting tasks under the corrected definition: **1153**, on which stale scores 0 of 1153 (0.00%) under our comparator.

## Tasks now counted as affected that were not

| database | q | head | drift | reads on the drifted collection |
| --- | ---: | --- | --- | --- |
| activity_1 | 3911 | Student | renest Rank | Faculty.FacID, Faculty.Rank |
| activity_1 | 3912 | Student | renest Rank | Faculty.FacID, Faculty.Rank |
| cre_Doc_Template_Mgt | 169 | Ref_Template_Types | retype Template_ID | Templates.Template_ID, Templates.Template_Type_Code |
| cre_Doc_Template_Mgt | 170 | Ref_Template_Types | retype Template_ID | Templates.Template_ID, Templates.Template_Type_Code |
| decoration_competition | 2629 | college | rename Country | member.College_ID, member.Country |
| dorm_1 | 3325 | Student | remove Age | Student.Age, Student.StuID |
| formula_1 | 1277 | results | renest year | races.name, races.raceId, races.year |
| formula_1 | 1278 | results | renest year | races.name, races.raceId, races.year |
| formula_1 | 1283 | drivers | renest year | races.raceId, races.year |
| formula_1 | 1284 | drivers | renest year | races.raceId, races.year |
| match_season | 646 | country | renest College | match_season.College, match_season.Country |
| network_2 | 2600 | PersonFriend | rename age | Person.age, Person.name |
| phone_1 | 619 | phone | retype Launch_year | chip_model.Launch_year, chip_model.Model_name, chip_model.RAM_MiB |
| phone_1 | 624 | phone | retype Launch_year | chip_model.Launch_year, chip_model.Model_name, chip_model.RAM_MiB |
| scientist_1 | 3770 | AssignedTo | renest Hours | Projects.Code, Projects.Hours, Projects.Name |
| scientist_1 | 3771 | AssignedTo | renest Hours | Projects.Code, Projects.Hours, Projects.Name |
| scientist_1 | 3772 | AssignedTo | renest Hours | Projects.Code, Projects.Hours |
| student_transcripts_tracking | 304 | Students | renest current_address_id | Students.current_address_id, Students.first_name, Students.permanent_address_id |
| wine_1 | 3785 | appellations | remove Price | wine.Appelation, wine.Price |
| wine_1 | 3786 | appellations | remove Price | wine.Appelation, wine.Price |
| wine_1 | 3791 | appellations | remove Price | wine.Appelation, wine.Name, wine.Price |
| wine_1 | 3792 | appellations | remove Price | wine.Appelation, wine.Name, wine.Price |

## Tasks no longer counted as affected

| database | q | head | drift |
| --- | ---: | --- | --- |
| allergy_1 | 311 | Has_Allergy | rename StuID |
| allergy_1 | 312 | Has_Allergy | rename StuID |
| baseball_1 | 2155 | home_game | remove team_id |
| baseball_1 | 2156 | home_game | remove team_id |
| bike_1 | 71 | trip | renest id |
| bike_1 | 72 | trip | renest id |
| bike_1 | 75 | trip | renest id |
| bike_1 | 113 | trip | renest id |
| bike_1 | 114 | trip | renest id |
| browser_web | 1095 | browser | remove id |
| car_1 | 67 | car_makers | rename Id |
| car_1 | 68 | car_makers | rename Id |
| car_1 | 69 | car_makers | rename Id |
| car_1 | 70 | car_makers | rename Id |
| climbing | 680 | mountain | rename Country |
| climbing | 681 | mountain | rename Country |
| climbing | 695 | mountain | rename Country |
| climbing | 696 | mountain | rename Country |
| coffee_shop | 482 | shop | rename Address |
| coffee_shop | 483 | shop | rename Address |
| coffee_shop | 484 | shop | rename Address |
| coffee_shop | 485 | shop | rename Address |
| cre_Doc_Control_Systems | 1231 | Ref_Document_Status | renest document_status_code |
| cre_Doc_Control_Systems | 1232 | Ref_Document_Status | renest document_status_code |
| cre_Doc_Template_Mgt | 125 | Documents | retype Template_ID |
| ... | | | 115 more in affected_delta.json |


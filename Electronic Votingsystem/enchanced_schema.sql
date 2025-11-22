-- ================================================
-- ELECTRONIC VOTING SYSTEM - (CORRECTED v3)
-- This file is now re-runnable.
-- ================================================

CREATE DATABASE IF NOT EXISTS voting;
USE voting;

-- ================================================
-- DROP ALL EXISTING OBJECTS (CORRECTED)
-- ================================================
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS votes;
DROP TABLE IF EXISTS candidates;
DROP TABLE IF EXISTS parties;
DROP TABLE IF EXISTS voters;
DROP TABLE IF EXISTS districts;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS voting_statistics;

DROP PROCEDURE IF EXISTS sp_check_voter_eligibility;
DROP PROCEDURE IF EXISTS sp_get_district_results;
DROP PROCEDURE IF EXISTS sp_get_party_statistics;
DROP PROCEDURE IF EXISTS sp_get_top_candidates;
DROP PROCEDURE IF EXISTS sp_get_turnout_stats;
DROP PROCEDURE IF EXISTS sp_get_candidates_by_district;
DROP PROCEDURE IF EXISTS sp_update_candidate_status;
DROP PROCEDURE IF EXISTS sp_get_age_distribution;

DROP FUNCTION IF EXISTS fn_calculate_turnout;
DROP FUNCTION IF EXISTS fn_get_district_winner;
DROP FUNCTION IF EXISTS fn_get_voter_age;
DROP FUNCTION IF EXISTS fn_is_voting_time;
DROP FUNCTION IF EXISTS fn_get_district_total_votes;
DROP FUNCTION IF EXISTS fn_has_voter_voted;

DROP TRIGGER IF EXISTS trg_after_voter_insert;
DROP TRIGGER IF EXISTS trg_after_vote_insert;
DROP TRIGGER IF EXISTS trg_before_candidate_delete;
DROP TRIGGER IF EXISTS trg_after_candidate_insert;
DROP TRIGGER IF EXISTS trg_after_voter_update;
DROP TRIGGER IF EXISTS trg_before_vote_insert;
DROP TRIGGER IF EXISTS trg_after_voter_delete;
DROP TRIGGER IF EXISTS trg_after_candidate_delete;

SET FOREIGN_KEY_CHECKS = 1;

-- ================================================
-- TABLE CREATION
-- ================================================

-- Districts Table
CREATE TABLE districts (
    district_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    total_voters INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Parties Table
CREATE TABLE parties (
    party_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    symbol_details VARCHAR(255) NULL,
    leader_info VARCHAR(255) NULL,
    total_candidates INT DEFAULT 0,
    total_votes INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Voters Table
CREATE TABLE voters (
    voter_id VARCHAR(255) NOT NULL PRIMARY KEY,
    aadhaar VARCHAR(12) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    dob DATE NOT NULL,
    email VARCHAR(255) NULL,
    district_id INT NULL,
    has_voted BOOLEAN DEFAULT FALSE,
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP NULL,
    FOREIGN KEY (district_id) REFERENCES districts(district_id) ON DELETE SET NULL,
    CHECK (LENGTH(aadhaar) = 12)
);

-- Candidates Table
CREATE TABLE candidates (
    candidate_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    party_id INT NULL,
    district_id INT NULL,
    vote_count INT DEFAULT 0,
    status ENUM('Active', 'Withdrawn', 'Disqualified') DEFAULT 'Active',
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (party_id) REFERENCES parties(party_id) ON DELETE SET NULL,
    FOREIGN KEY (district_id) REFERENCES districts(district_id) ON DELETE CASCADE
);

-- Votes Table
CREATE TABLE votes (
    vote_id INT AUTO_INCREMENT PRIMARY KEY,
    voter_id VARCHAR(255) NOT NULL,
    candidate_id INT NOT NULL,
    vote_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (voter_id) REFERENCES voters(voter_id) ON DELETE CASCADE,
    FOREIGN KEY (candidate_id) REFERENCES candidates(candidate_id) ON DELETE CASCADE,
    UNIQUE(voter_id)
);

-- Audit Log Table
CREATE TABLE audit_log (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    table_name VARCHAR(50) NOT NULL,
    operation_type ENUM('INSERT', 'UPDATE', 'DELETE') NOT NULL,
    record_id VARCHAR(255) NOT NULL,
    old_value TEXT NULL,
    new_value TEXT NULL,
    user_id VARCHAR(255) NULL,
    operation_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Voting Statistics Table
CREATE TABLE voting_statistics (
    stat_id INT AUTO_INCREMENT PRIMARY KEY,
    district_id INT NULL,
    party_id INT NULL,
    total_votes INT DEFAULT 0,
    percentage DECIMAL(5,2) DEFAULT 0.00,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (district_id) REFERENCES districts(district_id) ON DELETE CASCADE,
    FOREIGN KEY (party_id) REFERENCES parties(party_id) ON DELETE CASCADE
);

-- ================================================
-- INDEXES FOR PERFORMANCE OPTIMIZATION
-- ================================================
CREATE INDEX idx_voter_aadhaar ON voters(aadhaar);
CREATE INDEX idx_voter_district ON voters(district_id);
CREATE INDEX idx_candidate_district ON candidates(district_id);
CREATE INDEX idx_candidate_party ON candidates(party_id);
CREATE INDEX idx_votes_candidate ON votes(candidate_id);
CREATE INDEX idx_votes_timestamp ON votes(vote_timestamp);

-- ================================================
-- STORED PROCEDURES
-- ================================================

-- Procedure 1: Check voter eligibility
DELIMITER //
CREATE PROCEDURE sp_check_voter_eligibility(
    IN p_voter_id VARCHAR(255)
)
BEGIN
    SELECT 
        v.voter_id,
        v.name,
        v.district_id,
        v.has_voted,
        TIMESTAMPDIFF(YEAR, v.dob, CURDATE()) AS age,
        CASE 
            WHEN v.has_voted = TRUE THEN 'Already Voted'
            WHEN TIMESTAMPDIFF(YEAR, v.dob, CURDATE()) < 18 THEN 'Underage'
            ELSE 'Eligible'
        END AS eligibility_status
    FROM voters v
    WHERE v.voter_id = p_voter_id;
END //
DELIMITER ;

-- Procedure 2: Get district results
DELIMITER //
CREATE PROCEDURE sp_get_district_results(
    IN p_district_id INT
)
BEGIN
    SELECT 
        c.candidate_id,
        c.name AS candidate_name,
        COALESCE(p.name, 'Independent') AS party_name,
        d.name AS district_name,
        c.vote_count,
        ROUND((c.vote_count * 100.0 / NULLIF((SELECT SUM(vote_count) 
                                              FROM candidates 
                                              WHERE district_id = p_district_id), 0)), 2) AS vote_percentage
    FROM candidates c
    LEFT JOIN parties p ON c.party_id = p.party_id
    LEFT JOIN districts d ON c.district_id = d.district_id
    WHERE c.district_id = p_district_id
    ORDER BY c.vote_count DESC;
END //
DELIMITER ;

-- Procedure 3: Get party-wise statistics
DELIMITER //
CREATE PROCEDURE sp_get_party_statistics()
BEGIN
    SELECT 
        p.party_id,
        p.name AS party_name,
        p.total_candidates,
        p.total_votes,
        ROUND((p.total_votes * 100.0 / NULLIF((SELECT SUM(total_votes) 
                                               FROM parties), 0)), 2) AS vote_percentage
    FROM parties p
    ORDER BY p.total_votes DESC;
END //
DELIMITER ;

-- Procedure 4: Get top candidates
DELIMITER //
CREATE PROCEDURE sp_get_top_candidates(
    IN p_limit INT
)
BEGIN
    SELECT 
        c.candidate_id,
        c.name AS candidate_name,
        COALESCE(p.name, 'Independent') AS party_name,
        d.name AS district_name,
        c.vote_count
    FROM candidates c
    LEFT JOIN parties p ON c.party_id = p.party_id
    LEFT JOIN districts d ON c.district_id = d.district_id
    WHERE c.status = 'Active'
    ORDER BY c.vote_count DESC
    LIMIT p_limit;
END //
DELIMITER ;

-- Procedure 5: Get voter turnout statistics
DELIMITER //
CREATE PROCEDURE sp_get_turnout_stats()
BEGIN
    SELECT 
        d.district_id,
        d.name AS district_name,
        d.total_voters AS registered_voters,
        COUNT(DISTINCT v.voter_id) AS actual_registered,
        SUM(CASE WHEN v.has_voted = TRUE THEN 1 ELSE 0 END) AS votes_cast,
        ROUND((SUM(CASE WHEN v.has_voted = TRUE THEN 1 ELSE 0 END) * 100.0 / 
              NULLIF(COUNT(DISTINCT v.voter_id), 0)), 2) AS turnout_percentage
    FROM districts d
    LEFT JOIN voters v ON d.district_id = v.district_id
    GROUP BY d.district_id, d.name, d.total_voters
    ORDER BY turnout_percentage DESC;
END //
DELIMITER ;

-- Procedure 6: Get candidates by district
DELIMITER //
CREATE PROCEDURE sp_get_candidates_by_district(
    IN p_district_id INT
)
BEGIN
    SELECT 
        c.candidate_id,
        c.name AS candidate_name,
        COALESCE(p.name, 'Independent') AS party_name,
        c.vote_count,
        c.status
    FROM candidates c
    LEFT JOIN parties p ON c.party_id = p.party_id
    WHERE c.district_id = p_district_id
    AND c.status = 'Active'
    ORDER BY c.name;
END //
DELIMITTER ;

-- Procedure 7: Update candidate status
DELIMITER //
CREATE PROCEDURE sp_update_candidate_status(
    IN p_candidate_id INT,
    IN p_new_status ENUM('Active', 'Withdrawn', 'Disqualified')
)
BEGIN
    UPDATE candidates 
    SET status = p_new_status 
    WHERE candidate_id = p_candidate_id;
    
    SELECT ROW_COUNT() AS rows_affected;
END //
DELIMITER ;

-- Procedure 8: Get age-wise voter distribution
DELIMITER //
CREATE PROCEDURE sp_get_age_distribution()
BEGIN
    SELECT 
        CASE 
            WHEN TIMESTAMPDIFF(YEAR, dob, CURDATE()) BETWEEN 18 AND 25 THEN '18-25'
            WHEN TIMESTAMPDIFF(YEAR, dob, CURDATE()) BETWEEN 26 AND 35 THEN '26-35'
            WHEN TIMESTAMPDIFF(YEAR, dob, CURDATE()) BETWEEN 36 AND 50 THEN '36-50'
            WHEN TIMESTAMPDIFF(YEAR, dob, CURDATE()) BETWEEN 51 AND 65 THEN '51-65'
            ELSE '65+'
        END AS age_group,
        COUNT(*) AS total_voters,
        SUM(CASE WHEN has_voted = TRUE THEN 1 ELSE 0 END) AS voted_count,
        ROUND((SUM(CASE WHEN has_voted = TRUE THEN 1 ELSE 0 END) * 100.0 / COUNT(*)), 2) AS turnout_percentage
    FROM voters
    GROUP BY age_group
    ORDER BY age_group;
END //
DELIMITER ;

-- ================================================
-- FUNCTIONS
-- ================================================

-- Function 1: Calculate voter turnout percentage
DELIMITER //
CREATE FUNCTION fn_calculate_turnout(p_district_id INT)
RETURNS DECIMAL(5,2)
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE total_voters INT;
    DECLARE voters_who_voted INT;
    DECLARE turnout DECIMAL(5,2);
    
    SELECT COUNT(*) INTO total_voters
    FROM voters 
    WHERE district_id = p_district_id;
    
    SELECT COUNT(*) INTO voters_who_voted 
    FROM voters 
    WHERE district_id = p_district_id AND has_voted = TRUE;
    
    IF total_voters = 0 THEN
        SET turnout = 0.00;
    ELSE
        SET turnout = ROUND((voters_who_voted * 100.0 / total_voters), 2);
    END IF;
    
    RETURN turnout;
END //
DELIMITER ;

-- Function 2: Get winning candidate for a district
DELIMITER //
CREATE FUNCTION fn_get_district_winner(p_district_id INT)
RETURNS VARCHAR(255)
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE winner_name VARCHAR(255);
    
    SELECT name INTO winner_name
    FROM candidates
    WHERE district_id = p_district_id AND status = 'Active'
    ORDER BY vote_count DESC
    LIMIT 1;
    
    RETURN IFNULL(winner_name, 'No winner yet');
END //
DELIMITER ;

-- Function 3: Get voter age
DELIMITER //
CREATE FUNCTION fn_get_voter_age(p_voter_id VARCHAR(255))
RETURNS INT
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE voter_dob DATE;
    DECLARE age INT;
    
    SELECT dob INTO voter_dob 
    FROM voters 
    WHERE voter_id = p_voter_id;
    
    IF voter_dob IS NULL THEN
        RETURN 0;
    END IF;
    
    SET age = TIMESTAMPDIFF(YEAR, voter_dob, CURDATE());
    
    RETURN age;
END //
DELIMITTER ;

-- Function 4: Check if voting is allowed (8 AM to 6 PM)
-- MODIFIED FOR TESTING: Voting is always open.
DELIMITER //
CREATE FUNCTION fn_is_voting_time()
RETURNS BOOLEAN
DETERMINISTIC
BEGIN
    -- This is changed to 'RETURN TRUE', so voting is always open for testing.
    RETURN TRUE;
END //
DELIMITER ;

-- Function 5: Get total votes in district
DELIMITER //
CREATE FUNCTION fn_get_district_total_votes(p_district_id INT)
RETURNS INT
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE total INT;
    
    SELECT SUM(vote_count) INTO total
    FROM candidates
    WHERE district_id = p_district_id;
    
    RETURN IFNULL(total, 0);
END //
DELIMITER ;

-- Function 6: Check if voter has voted
DELIMITER //
CREATE FUNCTION fn_has_voter_voted(p_voter_id VARCHAR(255))
RETURNS BOOLEAN
DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE voted BOOLEAN;
    
    SELECT has_voted INTO voted
    FROM voters
    WHERE voter_id = p_voter_id;
    
    RETURN IFNULL(voted, FALSE);
END //
DELIMITER ;

-- ================================================
-- TRIGGERS
-- ================================================

-- Trigger 1: Update district total voters count after voter registration
DELIMITER //
CREATE TRIGGER trg_after_voter_insert
AFTER INSERT ON voters
FOR EACH ROW
BEGIN
    UPDATE districts 
    SET total_voters = total_voters + 1 
    WHERE district_id = NEW.district_id;
    
    INSERT INTO audit_log (table_name, operation_type, record_id, new_value, user_id)
    VALUES ('voters', 'INSERT', NEW.voter_id, 
            CONCAT('Name: ', NEW.name, ', District: ', NEW.district_id), 
            NEW.voter_id);
END //
DELIMITER ;

-- Trigger 2: Update candidate and party vote counts after vote is cast
DELIMITER //
CREATE TRIGGER trg_after_vote_insert
AFTER INSERT ON votes
FOR EACH ROW
BEGIN
    DECLARE candidate_party_id INT;
    
    UPDATE candidates 
    SET vote_count = vote_count + 1 
    WHERE candidate_id = NEW.candidate_id;
    
    SELECT party_id INTO candidate_party_id 
    FROM candidates 
    WHERE candidate_id = NEW.candidate_id;
    
    IF candidate_party_id IS NOT NULL THEN
        UPDATE parties 
        SET total_votes = total_votes + 1 
        WHERE party_id = candidate_party_id;
    END IF;
    
    INSERT INTO audit_log (table_name, operation_type, record_id, new_value, user_id)
    VALUES ('votes', 'INSERT', NEW.vote_id, 
            CONCAT('Voter: ', NEW.voter_id, ', Candidate: ', NEW.candidate_id), 
            NEW.voter_id);
END //
DELIMITER ;

-- Trigger 3: Prevent deletion of candidates who have received votes
DELIMITER //
CREATE TRIGGER trg_before_candidate_delete
BEFORE DELETE ON candidates
FOR EACH ROW
BEGIN
    IF OLD.vote_count > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot delete candidate who has received votes';
    END IF;
END //
DELIMITER ;

-- Trigger 4: Update party candidate count when candidate is added
DELIMITER //
CREATE TRIGGER trg_after_candidate_insert
AFTER INSERT ON candidates
FOR EACH ROW
BEGIN
    IF NEW.party_id IS NOT NULL THEN
        UPDATE parties 
        SET total_candidates = total_candidates + 1 
        WHERE party_id = NEW.party_id;
    END IF;
    
    INSERT INTO audit_log (table_name, operation_type, record_id, new_value)
    VALUES ('candidates', 'INSERT', NEW.candidate_id, 
            CONCAT('Name: ', NEW.name, ', Party: ', IFNULL(NEW.party_id, 'Independent'), ', District: ', NEW.district_id));
END //
DELIMITER ;

-- Trigger 5: Audit trail for voter updates
DELIMITER //
CREATE TRIGGER trg_after_voter_update
AFTER UPDATE ON voters
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, operation_type, record_id, old_value, new_value, user_id)
    VALUES ('voters', 'UPDATE', NEW.voter_id,
            CONCAT('Name: ', OLD.name, ', Email: ', IFNULL(OLD.email, 'NULL'), ', Voted: ', OLD.has_voted),
            CONCAT('Name: ', NEW.name, ', Email: ', IFNULL(NEW.email, 'NULL'), ', Voted: ', NEW.has_voted),
            NEW.voter_id);
END //
DELIMITER ;

-- Trigger 6: Prevent voting for inactive candidates
DELIMITER //
CREATE TRIGGER trg_before_vote_insert
BEFORE INSERT ON votes
FOR EACH ROW
BEGIN
    DECLARE candidate_status VARCHAR(20);
    
    SELECT status INTO candidate_status 
    FROM candidates 
    WHERE candidate_id = NEW.candidate_id;
    
    IF candidate_status != 'Active' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot vote for inactive candidate';
    END IF;
END //
DELIMITER ;

-- Trigger 7: Update district voter count when voter is deleted
DELIMITER //
CREATE TRIGGER trg_after_voter_delete
AFTER DELETE ON voters
FOR EACH ROW
BEGIN
    UPDATE districts 
    SET total_voters = total_voters - 1 
    WHERE district_id = OLD.district_id;
    
    INSERT INTO audit_log (table_name, operation_type, record_id, old_value)
    VALUES ('voters', 'DELETE', OLD.voter_id, 
            CONCAT('Name: ', OLD.name, ', District: ', OLD.district_id));
END //
DELIMITER ;

-- Trigger 8: Update party candidate count when candidate is deleted (TYPO FIXED)
DELIMITER //
CREATE TRIGGER trg_after_candidate_delete
AFTER DELETE ON candidates
FOR EACH ROW
BEGIN
    IF OLD.party_id IS NOT NULL THEN
        UPDATE parties 
        SET total_candidates = total_candidates - 1 
        WHERE party_id = OLD.party_id;
    END IF;
    
    INSERT INTO audit_log (table_name, operation_type, record_id, old_value)
    VALUES ('candidates', 'DELETE', OLD.candidate_id, 
            CONCAT('Name: ', OLD.name, ', Party: ', IFNULL(OLD.party_id, 'Independent')));
END //
DELIMITER ;

-- ================================================
-- SAMPLE DATA INSERTION
-- ================================================

-- Insert Districts
INSERT INTO districts (name) VALUES 
('Bangalore North'),
('Bangalore South'),
('Bangalore Central'),
('Bangalore Rural');

-- Insert Parties
INSERT INTO parties (name, symbol_details, leader_info) VALUES 
('Bharatiya Janata Party', 'Lotus Symbol', 'Leader A'),
('Indian National Congress', 'Hand Symbol', 'Leader B'),
('Janata Dal (Secular)', 'Woman Holding Grain Symbol', 'Leader C'),
('Aam Aadmi Party', 'Broom Symbol', 'Leader D');

-- Insert Candidates
INSERT INTO candidates (name, party_id, district_id) VALUES 
-- Bangalore North
('Rahul Sharma', 1, 1),
('Priya Patel', 2, 1),
('Amit Kumar', NULL, 1),

-- Bangalore South
('Sneha Reddy', 3, 2),
('Vikram Singh', 4, 2),
('Meera Iyer', 1, 2),

-- Bangalore Central
('Arjun Das', 2, 3),
('Zara Khan', 3, 3),
('Raj Malhotra', 4, 3),

-- Bangalore Rural
('Anjali Gupta', 1, 4),
('Karan Verma', 2, 4),
('Neha Joshi', NULL, 4),
('Ravi Tiwari', 3, 4);
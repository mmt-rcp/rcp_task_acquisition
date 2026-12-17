import os
import sqlite3
import typing
from pathlib import Path

from rcp_task_acquisition.models.participant import Participant, ParticipantIdType
from rcp_task_acquisition.utils.logger import get_logger

logger = get_logger(__name__)


class ParticipantDatabase:
    cursor: sqlite3.Cursor  # forcing as present for now.

    def __init__(self) -> None:
        self.connection: sqlite3.Connection | None = None
        self.cursor: sqlite3.Cursor = None  # type: ignore

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def connect(self, filepath: Path, filename: str = "participants.db") -> None:
        db_path = Path(filepath)
        db_path.mkdir(parents=True, exist_ok=True)
        file = os.path.join(db_path, filename)
        conn = self.connection = sqlite3.connect(file)
        self.cursor = conn.cursor()

        # if table doesn't exist, create it
        create_table = """
        CREATE TABLE IF NOT EXISTS Participants (
            ParticipantId VARCHAR(255) PRIMARY KEY,
            LastName VARCHAR(255),
            FirstName VARCHAR(255),
            Age VARCHAR(255),
            Diagnosis VARCHAR(255)
            );
        """
        self.cursor.execute(create_table)
        conn.commit()

    def get_participants_list(self) -> list[Participant]:
        select = """
        SELECT 
            ParticipantId AS id, 
            FirstName AS first_name, 
            LastName AS last_name,
            Diagnosis AS diagnosis, 
            Age AS age
        FROM Participants
        """
        query = self.cursor.execute(select)
        col_names = [d[0] for d in query.description]
        patients = []
        for row in query.fetchall():
            try:
                kw = dict((col_names[i], row[i]) for i in range(len(col_names)))
                patient = Participant(**kw)
            except Exception as err:
                logger.error("Could not create patient: %s", err)
                continue
            age = typing.cast(str, typing.cast(object, patient.age))
            if age.isnumeric():
                patient.age = int(age)
            else:
                logger.warning(
                    "Invalid age for patient %s: %s ; patient age will be 0", patient.id, age
                )
                patient.age = 0
            patients.append(patient)
        return patients

    def remove_participant(self, participant_id: ParticipantIdType) -> None:
        assert self.connection is not None
        remove = f"DELETE FROM Participants WHERE ParticipantId = ?;"
        self.cursor.execute(remove, (participant_id,))
        self.connection.commit()

    def add_participant(
        self,
        participant_id: ParticipantIdType,
        first_name: str,
        last_name: str,
        age: int,
        diagnosis: str,
    ):
        assert self.connection is not None
        insert_or_update = """
        INSERT INTO Participants (
            ParticipantId,
            FirstName,
            LastName,
            Age,
            Diagnosis
        ) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (ParticipantId) DO 
        UPDATE SET
            FirstName = ?,
            LastName = ?,
            Age = ?,
            Diagnosis = ?
        WHERE ParticipantId = ? 
        """
        s_age = str(age)  # given current db have been created with VARCHAR age
        args = (participant_id, first_name, last_name, s_age, diagnosis)
        args2 = args[1:] + args[:1]  # put participant_id last
        all_args = args + args2

        try:
            self.cursor.execute(insert_or_update, all_args)
            self.connection.commit()
            logger.debug("successfully added row to DB")
            return True, participant_id
        except Exception as err:
            logger.error("error adding to db: %s", err)
            return False, ""

    def update_patient(self, patient: Participant) -> None:
        assert self.connection is not None
        update = """
        UPDATE Participants
        SET
            FirstName = ?,
            LastName = ?,
            Age = ?,
            Diagnosis = ?
        WHERE ParticipantId = ?
        """
        args = (
            patient.first_name,
            patient.last_name,
            patient.age,
            patient.diagnosis,
            patient.id,
        )
        self.cursor.execute(update, args)
        self.connection.commit()
        logger.debug("patient %s updated to db", patient.id)

    def close(self):
        cursor = self.cursor
        if cursor is not None:
            self.cursor.close()
        conn = self.connection
        if conn is not None:
            conn.close()
            self.connection = None

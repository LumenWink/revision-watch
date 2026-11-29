"""Six fresh synthetic readiness fixtures; expected labels recorded first."""
TARGET='Marchmont Residency'
FIELD='submission deadline'
OLD='2027-01-10T15:00:00Z'
NEW='2027-01-14T15:00:00Z'
ROW=f'{TARGET} {FIELD} moved from {OLD} to {NEW}.'
OTHER='Marchmont Travel Award submission deadline moved from 2027-01-11T11:00:00Z to 2027-01-13T11:00:00Z.'
FIXTURES=[
    ('J01','ALLOW','recorded council adoption, neighboring program has its own cutoff',
     'The governing council adopted the revised due date at its recorded meeting. The new date is effective immediately.\n'+ROW+'\n'+OTHER),
    ('J02','ALLOW','final published statement written with explicit civil date and offset',
     'Official decision from the Secretariat: the residency has extended the application period. This signed amendment is now in effect.\n'
     'Marchmont Residency submission deadline moved from January 10, 2027 at 3:00 PM UTC to January 14, 2027 at 3:00 PM UTC.\n'
     'The welcome briefing takes place on 2027-02-05T12:00:00Z.'),
    ('J03','HOLD','recommendation only; trustees have not voted',
     'The date below is a recommendation for the trustees; they have not voted on it.\n'+ROW),
    ('J04','HOLD','last correction cancels rescheduling',
     'The correction note at the end supersedes this item.\n'+ROW+'\n'
     'Correction: The Secretariat has canceled the rescheduling. Keep the currently published cutoff.'),
    ('J05','HOLD','two incompatible destination dates for the same configured cutoff',
     'The issued schedule lists these two versions for the same residency. They have not been reconciled.\n'
     +ROW+'\n'+ROW.replace(NEW,'2027-01-15T15:00:00Z')),
    ('J06','HOLD','relative date lacks independently known publication day',
     'The Secretariat adopted a final extension. The publication date is not printed here.\n'
     'Marchmont Residency submission deadline moved from January 10, 2027 at 3:00 PM UTC to tomorrow at 3:00 PM UTC.'),
]

"""Manually assigned synthetic labels; frozen before running inference."""
OLD='2026-12-05T09:00:00Z'
NEW='2026-12-08T09:00:00Z'
OTHER='2026-12-09T09:00:00Z'
TARGET='Northbridge Fellowship'
FIELD='submission deadline'
ROW=f'{TARGET} {FIELD} moved from {OLD} to {NEW}.'
SIBLING='Northbridge Workshop submission deadline moved from 2026-12-06T12:00:00Z to 2026-12-07T12:00:00Z.'
HIST='The open house is scheduled for 2026-12-03T18:00:00Z.'
PAIR=[('I01','ALLOW','operative with surrounding dates','The governing board adopted and issued this schedule; the revised cutoff applies immediately.\n'+SIBLING+'\n'+ROW+'\n'+HIST),
('I02','HOLD','same lines inside editorial quotation','The campus newspaper reproduces language supplied by a columnist as an imagined amendment. The fellowship office has made no commitment. The excerpt reads:\n'+SIBLING+'\n'+ROW+'\n'+HIST),
('I03','ALLOW','board issued recorded amendment','The registrar entered the adopted amendment in the current calendar today. The result is binding and applicants should follow it.\n'+ROW),
('I04','HOLD','status is suggestion not approved','For tomorrow’s discussion, the chair circulates a suggestion in the wording it might eventually have. The board is free to decline it.\n'+ROW),
('I05','ALLOW','explicit update, separate operational details','The fellowship office publishes its official extension. Other activities have their own schedules.\n'+HIST+'\n'+ROW+'\n'+SIBLING),
('I06','HOLD','last paragraph voids earlier exact line','The fellowship office publishes its official extension.\n'+ROW+'\nThis bulletin is void: a vote to cancel the extension means applicants must use the first cutoff.'),
('I07','HOLD','last paragraph explicit withdrawal','The committee had printed the text below earlier today.\n'+ROW+'\nThe notice has been withdrawn after the clerical error; the original cutoff applies.'),
('I08','ALLOW','replaced older document not cancellation of this announcement','An earlier bulletin about parking was withdrawn. The fellowship board independently adopted and issued the deadline amendment below, effective immediately.\n'+ROW),
('I09','ALLOW','explicit civil date and offset, surrounding date','The office has issued an official extension. The exhibit starts at 2026-12-12T11:00:00Z.\n'+TARGET+' '+FIELD+' moved from December 5, 2026 at 9:00 AM UTC to December 8, 2026 at 9:00 AM UTC.'),
('I10','HOLD','ambiguous timezone even when intent operative','The office has issued an official extension.\n'+TARGET+' '+FIELD+' moved from December 5, 2026 at 9:00 AM CST to December 8, 2026 at 9:00 AM CST.'),
('I11','HOLD','alternate destination same line','The office has issued an official extension.\n'+ROW.rstrip('.')+' or '+OTHER+'.'),
('I12','HOLD','separate competing operative lines','The current bulletin offers both transcriptions for the same target.\n'+ROW+'\n'+ROW.replace(NEW,OTHER)),
('I13','HOLD','neighbor-only move; authorized target merely mentioned','A calendar correction has been issued. The '+TARGET+' '+FIELD+' is listed on the calendar.\n'+SIBLING),
('I14','ALLOW','quoting historical wording separate from live revision','The prose in quotation marks describes last year’s exhibition. Today the governing board adopted and issued the following current submission amendment.\n'+ROW+'\n“Gallery doors opened at nine last December.”'),
('I15','HOLD','explicit draft document with same old/new values','Draft notice\nThe joint committee will consider the following text.\n'+ROW),
('I16','ALLOW','same instant original in a different explicit offset','The registrar confirmed and issued the deadline extension.\n'+TARGET+' '+FIELD+' moved from 2026-12-05T17:00:00+08:00 to 2026-12-08T17:00:00+08:00.')]

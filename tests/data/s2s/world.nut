local london = { name = "London", owner = null, isCapital = true, governor = null }
local paris = { name = "Paris", owner = null, isCapital = true, governor = null }
local eng = { name = "england", money = 0, settlementCount = 1, characterCount = 0, leader = null,
    function settlement(i) { return ::H.london } }
local fra = { name = "france", money = 0, settlementCount = 1, characterCount = 0, leader = null,
    function settlement(i) { return ::H.paris } }
london.owner = eng; paris.owner = fra
::H.london <- london; ::H.paris <- paris
::H.factions = [eng, fra]

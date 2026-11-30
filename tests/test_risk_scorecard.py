import unittest

from screening.risk_scorecard import overall_score, scorecard_rows


class RiskScorecardTests(unittest.TestCase):
    def setUp(self):
        self.model = {
            'metrics': {'loan': 75, 'purchase_price': 100, 'dscr': .95, 'monthly_debt_payment': 4},
            'effective_assumptions': {'financing': 'repayment', 'lease_remaining_months': 60},
            'monthly': [{'scheduled_rent': 100, 'lost_rent': 5}],
            'operating_costs': [{'annual': 0} for _ in range(10)],
            'property_context': {'facts': [{'label': 'River / sea flood risk', 'value': 'Very Low'}]},
            'scenarios': [],
        }
        self.property = {'epc_rating': 'D'}

    def scores(self):
        return {row[0]: row[-1] for row in scorecard_rows(self.model, self.property)}

    def test_each_band_and_its_boundaries(self):
        for loan, score in [(40,1),(40.01,2),(60,2),(60.01,3),(75,3),(75.01,4),(85,4),(85.01,5)]:
            self.model['metrics']['loan'] = loan
            self.assertEqual(self.scores()['Leverage'],score)
        for dscr, score in [(1.75,1),(1.74,2),(1.5,2),(1.49,3),(1.25,3),(1.24,4),(1,4),(.99,5)]:
            self.model['metrics']['dscr'] = dscr
            self.assertEqual(self.scores()['Borrowing'],score)
        for lost, score in [(2,1),(2.01,2),(5,2),(5.01,3),(10,3),(10.01,4),(20,4),(20.01,5)]:
            self.model['monthly'][0]['lost_rent'] = lost
            self.assertEqual(self.scores()['Letting and occupancy'],score)
        for missing, score in [(0,1),(1,2),(2,3),(3,4),(5,4),(6,5),(10,5)]:
            self.model['operating_costs'] = [{'annual':None if i<missing else 0} for i in range(10)]
            self.assertEqual(self.scores()['Management and budget'],score)

    def test_environment_uses_worse_of_two_known_indicators(self):
        for epc, flood, expected in [('A','very low',1),('C','Low',2),('D','Medium',3),
                                     ('E','low',4),('B','High',4),('B','Very high',5),('G','High',5),
                                     ('A','Unresolved',None),('unknown','Low',None)]:
            self.property['epc_rating'] = epc
            self.model['property_context']['facts'][0]['value'] = flood
            self.assertEqual(self.scores()['Environment'],expected)

    def test_unrated_inputs_and_cash_purchases(self):
        self.model['monthly'] = []
        self.model['operating_costs'] = []
        self.model['metrics'].update(loan=None,purchase_price=None,dscr=None)
        self.model['property_context']['facts'] = []
        self.assertEqual(list(self.scores().values()),[None]*5)
        self.model['effective_assumptions']['financing'] = 'cash'
        self.model['metrics']['loan'] = 0
        self.assertEqual(list(self.scores().values()),[1,1,None,None,None])

    def test_overall_is_average_of_rated_themes_to_one_decimal(self):
        self.assertEqual(overall_score([5,5,4,4,3]),4.2)
        self.assertEqual(overall_score([3,None,3,3,4]),3.3)
        self.assertIsNone(overall_score([None,2,None,None,3]))

    def test_decimal_badges_use_the_nearest_colour_and_keep_the_numeric_score(self):
        from screening.report_visuals import RiskBadge
        for score, band in [(1.3,1),(2.4,2),(2.5,3),(4.2,4),(4.5,5),(None,None)]:
            badge = RiskBadge(score,'Helvetica',8)
            self.assertEqual(badge.background,RiskBadge(band,'Helvetica',8).background)
            self.assertEqual(badge.text,'N/R' if score is None else f'{score}/5')

    def test_lost_rent_includes_empty_months_and_weights_each_pound_equally(self):
        self.model['monthly'] = [{'scheduled_rent':100,'lost_rent':100},
                                 {'scheduled_rent':900,'lost_rent':0}]
        self.assertEqual(self.scores()['Letting and occupancy'],3)
        self.property['asset_class'] = 'commercial'
        self.assertEqual(self.scores()['Letting and occupancy'],3)
        self.model['monthly'][1]['lost_rent'] = None
        self.assertIsNone(self.scores()['Letting and occupancy'])

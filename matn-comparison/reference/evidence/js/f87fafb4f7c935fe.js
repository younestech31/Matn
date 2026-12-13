$(document).ready(function(){

	//*******************************************
	/*	PRINT BUTTON
	/********************************************/

	$('.print-btn').click( function(){
		window.print();
	});


	//*******************************************
	/*	INBOX PAGE
	/********************************************/

	// star icon toggle
	$('.inbox .message-table td i').clickToggle( 
		function(){
			$(this).removeClass('fa-star-o').addClass('fa-star');
		},
		function(){
			$(this).removeClass('fa-star').addClass('fa-star-o');
		}
	);

	var anyChecked = false;
	var activated = false;

	// inbox checkbox toggle function
	$('.inbox .message-table .fancy-checkbox').change( function(){
		if( $(this).find(':checkbox').is(':checked') ){
			$(this).parents('tr').addClass('highlighted');
		} else {
			$(this).parents('tr').removeClass('highlighted');
		}

		// show/hide top menu
		$('.inbox .message-table .fancy-checkbox').each( function() {
			if( $(this).find(':checkbox').is(':checked') ) {
				$('.inbox .top-menu-group1').removeClass('hide');
				$('.inbox .top-menu-label').removeClass('hide');
				anyChecked = true;

				return false;
			}else {
				$('.inbox .top-menu-group1').addClass('hide');
				$('.inbox .top-menu-label').addClass('hide');
				anyChecked = false;
			}
		});

		if( anyChecked && !activated ) {
			$('.inbox .top-menu-more ul li').toggleMenuItem();
			activated = true;
		}else if( !anyChecked ) {
			$('.inbox .top-menu-more ul li').toggleMenuItem();
			activated = false;
		}

	});

	$.fn.toggleMenuItem = function() {
		$(this).each( function() {
			if( $(this).hasClass('hide') ) {
				$(this).removeClass('hide')
			}else {
				$(this).addClass('hide')
			}
		});
	}

	// inbox check all message
	$('.inbox .top-menu .fancy-checkbox-all').change( function() {
		if( $(this).find(':checkbox').is(':checked') ) {
			$('.inbox .message-table .fancy-checkbox').find(':checkbox').prop('checked', true);
			$('.inbox .message-table tr').addClass('highlighted');

			$('.inbox .top-menu-group1').removeClass('hide');
			$('.inbox .top-menu-label').removeClass('hide');
			$('.inbox .top-menu-more ul li').toggleMenuItem();
		}else {
			$('.inbox .message-table .fancy-checkbox').find(':checkbox').prop('checked', false);
			$('.inbox .message-table tr').removeClass('highlighted');

			$('.inbox .top-menu-group1').addClass('hide');
			$('.inbox .top-menu-label').addClass('hide');
			$('.inbox .top-menu-more ul li').toggleMenuItem();
		}

	});

	// inbox responsive left nav
	$('.inbox-nav-toggle').click( function() {
		$('.inbox-left-menu').toggleClass('active');
	});

	// create/compose new message
	if( $('.new-message-editor').length > 0 ) {
		$('.new-message-editor').summernote({
			height: 300
		});
	}

	// reply from view single message
	$('.reply-box, .btn-reply').click( function() {

		// divided by two, so we can see half of the sender message and text editor
		$('html, body').animate({
			scrollTop: $("#reply-section").offset().top / 2
		}, 1000);

		$('.reply-box').summernote({
			focus: true,
			height: 300,
		}).code('');
	});


	//*******************************************
	/*  SEARCH RESULTS
	/********************************************/

	if( $('body.search-results').length > 0 ) {
		$('.multiselect-single-lg').multiselect({
			buttonClass: 'btn btn-default btn-lg',
			templates: {
				li: '<li><a href="javascript:void(0);"><label><i></i></label></a></li>' // mandatory for single selection
			}
		});

		var sliderChanged = function() {
			$('#result-label').text( theSlider.getValue() );
		}

		var theSlider = $('#settings-result-slider').slider({
						min: 5,
						max: 30,
						value: 10,
						step: 5,
						tooltip: 'hide',
						handle: 'square'
					}).on('slide', sliderChanged).data('slider');

		$('#result-label').text( theSlider.getValue() );
	}


	//*******************************************
	/*  PROJECT LIST PAGE: PROGRESS
	/********************************************/

	if( $('.project-list .progress-bar').length > 0 ) {
		$('.project-list .progress-bar').progressbar({
			display_text: 'fill',
		});
	}


	//*******************************************
	/*  PROJECT PAGE: PROGRESS
	/********************************************/

	if( $('.project-progress .easy-pie-chart').length > 0 ) {
		$('.project-progress .easy-pie-chart').easyPieChart({
			size: 100,
			barColor: '#7bae16',
			trackColor: 'rgba(73, 73, 73, 0.2)',
			scaleColor: false,
			lineWidth: 5,
			lineCap: "square",
			animate: 800
		});
	}


	//*******************************************
	/*  FILE MANAGER
	/********************************************/

	if($('#tree-file-manager').length > 0) {

		// file manager datatable
		var fileTable = $('#datatable-file-manager').DataTable({
			dom: 'T<"clear">',
			scrollY: "500px",
			scrollCollapse: true,
			paging: false,
			bFilter: false,
			bInfo: false,
			tableTools: {
				"sRowSelect": "os",
				"aButtons": [ ]
			},
			"language": {
				"emptyTable": "لا يوجد أي ملف في هذا المستند."
			},			
		});
		function datatabletest (p) {
			$.ajax({
				type: 'POST',
				url: 'ajax/brouillons.php',
				data: {p:p},
				dataType: 'json',
				cache: false,
				success: function(result) {
					fileTable.clear().rows.add(result['data']).draw();
				},
			});
		}
		// root directory
		datatabletest();

		// file manager tree
		$('#tree-file-manager').jstree({
			'core' : {
				'data' : {
					"url" : "ajax/draft_file_list.php",
				},
				"check_callback" : true,
				"multiple" : false
			},
			'plugins' : ["types", "contextmenu"],
			'types' : {
				'default' : {
					'icon' : 'fa fa-folder'
				},
				'text' : {
					'icon' : 'fa fa-file-text-o'
				},
				'pdf' : {
					'icon' : 'fa fa-file-pdf-o'
				},
				'word' : {
					'icon' : 'fa fa-file-word-o'
				},
				'excel' : {
					'icon' : 'fa fa-file-excel-o'
				},
				'ppt' : {
					'icon' : 'fa fa-file-powerpoint-o'
				},
				'img' : {
					'icon' : 'fa fa-file-image-o'
				},
				'zip' : {
					'icon' : 'fa fa-file-zip-o'
				}
			}

		}).on('select_node.jstree', function(e, data) {
			var nodeType = data.instance.get_node(data.selected).type;
			// since multiple selection is disabled, it's ok not to iterate array (data.selected)
			datatabletest(data.selected);

			if($("#datatable-file-manager td").length > 0) {
				$("#datatable-file-manager td").contextmenu(function() {
					alert( "Handler for .contextmenu() called.");
				});
			}
		});

		$('#datatable-file-manager tbody').on( 'mousedown', 'tr', function (e) {
			// if right click
			if(e.button == 2) {
				document.oncontextmenu = function() {return false;};

				if($(this).hasClass('DTTT_selected')) {
					$(this).removeClass('DTTT_selected');
				} else {
					fileTable.$('tr.DTTT_selected').removeClass('DTTT_selected');
					$(this).addClass('DTTT_selected');
				}
			}
			// else if left click and ctrl/meta key released
			else if((e.button == 0) && !(e.ctrlKey || e.metaKey) ){
				fileTable.$('tr.DTTT_selected').removeClass('DTTT_selected');
				$(this).addClass('DTTT_selected');
			}

		});
	}

}); // end ready function

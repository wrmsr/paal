.text
.balign 16
.globl remat
remat:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -64
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	add s4, a0, 8
	li t0, 8
	sub s2, a0, t0
	li t0, 8
	mv s3, a1
	sub a1, a0, t0
	mv s1, a0
	add a0, a0, 8
	mv a7, a1
	mv a6, a0
	mv a5, s1
	mv a4, a1
	mv a3, a0
	mv s5, a2
	mv a2, s1
	call sum8
	mv a2, s5
	mv a1, s3
	mv t6, a0
	mv a0, s1
	mv s1, t6
	bnez a1, .L3
	mv s4, s2
	mv s2, a0
	add a0, a0, 8
	li t0, 8
	mv s3, a2
	sub a2, s2, t0
	mv a7, s2
	mv a6, a0
	mv a5, a2
	mv a4, s2
	mv a3, a0
	mv a1, s2
	call sum8
	mv a2, s3
	mv t0, a0
	mv a0, s2
	j .L4
.L3:
	add a1, a0, 8
	li t0, 8
	mv s2, a0
	sub a0, a0, t0
	mv a7, a1
	mv a6, a0
	mv a5, s2
	mv a4, a1
	mv a3, a0
	mv s3, a2
	mv a2, s2
	call sum8
	mv a2, s3
	mv t0, a0
	mv a0, s2
.L4:
	add s2, s1, t0
	li t0, 0
	mv s1, t0
.L6:
	li t0, 8
	mv s5, a2
	sub a2, a0, t0
	add a1, a0, 8
	mv a7, s4
	mv a6, a0
	mv a5, a2
	mv a4, a1
	mv a3, a0
	mv s3, a0
	call sum8
	mv a2, s5
	mv t0, a0
	mv a0, s3
	add s3, s2, t0
	addw s1, s1, 1
	sltu t1, s1, a2
	beqz t1, .L8
	mv s2, s3
	j .L6
.L8:
	add a0, s2, t0
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type remat, @function
.size remat, .-remat
/* end function remat */

.section .note.GNU-stack,"",@progbits
